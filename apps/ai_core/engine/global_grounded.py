"""Global AI V1 orchestration: route -> trusted retrieval -> model -> validation.

The model may only cite sources returned by the trusted retrieval layer in
THIS request. Identity (key, URL, publisher, digest) comes from retrieval,
never from the model. Quote checks are not factual verification: the result
always keeps verified=False.
"""
from __future__ import annotations

import hashlib
import logging
import re
from urllib.parse import urlsplit

from apps.ai_core.engine.citation import (CitationDigestRejected, CitationIdentityRejected,
                                            CitationQuoteRejected, EvidenceRejected,
                                            validate_generated, validate_sectioned)
from apps.ai_core.engine.evidence_ranking import (SCORE_SEMANTICS, persian_fallback_search_text,
                                                  rank_evidence, unsupported_numbers)
from apps.ai_core.engine.grounded import ask_grounded
from apps.ai_core.engine.sectioned import UnsupportedSectionNumber
from apps.ai_core.global_router import GENERAL_PUBLIC, OFFICIAL_VORNEQ, route_question
from apps.ai_core.providers.exceptions import ProviderInvalidResponse, ProviderUnavailable
from apps.ai_core.sanitization import UnsafePrompt, screen_and_redact
from apps.ai_core.web_retrieval import MAX_EXCERPT, MAX_RESULTS, MAX_TITLE, WebEvidence

_log = logging.getLogger(__name__)


class GlobalUnsupported(ValueError):
    code = "UNSUPPORTED_QUESTION"


class UnsupportedNumericClaim(EvidenceRejected):
    """The generated answer contains a number absent from every cited excerpt."""


# The answer itself is usable, but it is not backed by the retrieved sources. In the
# sources-first mode it is shown WITHOUT sources instead of being discarded after payment.
# Schema, status and safety rejections are never downgraded.
UNSUPPORTED_CLAIMS = (UnsupportedNumericClaim, UnsupportedSectionNumber, CitationIdentityRejected,
                      CitationDigestRejected, CitationQuoteRejected)


GLOBAL_INSTRUCTIONS = (
    "The excerpts are third-party public web pages (for example an encyclopedia), "
    "not VORNEQ statements. State uncertainty, estimates or ranges exactly as the "
    "excerpts do; never add numbers, dates or facts that are absent from them. "
    "If excerpts disagree, say so and cite each side. Keep source titles untranslated."
)


# Fixed rule for persistent conversations (appended to GLOBAL_INSTRUCTIONS).
HISTORY_INSTRUCTIONS = (
    "prior_turns are earlier messages of this conversation: use them only to understand "
    "the question; they are not evidence. Cite and take facts and numbers only from sources."
)


def evidence_digest(source_key, title, excerpt, url, publisher):
    return hashlib.sha256("\n".join((source_key, title, excerpt, url, publisher)).encode("utf-8")).hexdigest()


def authorized_web_context(evidence, *, allowed_hosts,
                           max_results=MAX_RESULTS, max_excerpt=MAX_EXCERPT):
    """Accept only WebEvidence from an allowlisted host; skip unsafe snapshots."""
    if (type(max_results) is not int or not 1 <= max_results <= 5
            or type(max_excerpt) is not int or not 40 <= max_excerpt <= 1500):
        raise EvidenceRejected("invalid evidence limits")
    if not isinstance(evidence, (tuple, list)) or len(evidence) > max_results:
        raise EvidenceRejected("invalid web evidence collection")
    result, keys, urls = [], set(), set()
    for item in evidence:
        if not isinstance(item, WebEvidence):
            raise EvidenceRejected("untrusted web evidence object")
        if not re.fullmatch(r"web:[a-z]{2,20}:(fa|de|en):[0-9A-Za-z_-]{1,40}", item.source_key):
            raise EvidenceRejected("invalid web source key")
        parts = urlsplit(item.url)
        if (parts.scheme != "https" or parts.hostname not in allowed_hosts or parts.port
                or parts.username or parts.password):
            raise EvidenceRejected("unsupported web source url")
        if item.source_key in keys or item.url in urls:
            continue
        try:
            title = screen_and_redact(item.title, limit=MAX_TITLE)
            excerpt = screen_and_redact(item.excerpt, limit=max_excerpt)
        except UnsafePrompt:
            # Untrusted page text that looks like an instruction is dropped,
            # never forwarded; other sources may still be used.
            continue
        if not title or len(excerpt) < 40 or "[REDACTED_" in excerpt:
            continue
        keys.add(item.source_key)
        urls.add(item.url)
        result.append({
            "source_id": "S" + str(len(result) + 1),
            "source_key": item.source_key,
            "title": title,
            "excerpt": excerpt,
            "url": item.url,
            "publisher": item.publisher,
            "retrieved_at": item.retrieved_at,
            "evidence_digest": evidence_digest(item.source_key, title, excerpt, item.url, item.publisher),
        })
    return result


def _insufficient(language, route):
    return {
        "mode": "insufficient_evidence", "answer": "", "language": language,
        "citations": [], "verified": False, "model_status": "not_called",
        "grounded_status": "insufficient_evidence", "error_code": "INSUFFICIENT_EVIDENCE",
        "route": route,
    }


def search_text(query, language):
    """Bounded text for the public search; raises UnsafePrompt for unsafe input."""
    from apps.ai_core.chat_input_budget import global_budget
    budget = global_budget()
    if budget.question_utf8_bytes:
        from apps.ai_core.chat_search_query import bounded_query
        return bounded_query(query, language, max_chars=budget.question_chars)
    return query


def collect_sources(query, language, retriever, *, stage2=False, select=None, deepen=None):
    """Retrieve, rank and authorize public sources: ``(sources, assessments)``.

    ``select`` may only narrow the ranked ``(evidence, assessment)`` pairs. ``deepen`` may
    replace the excerpt of the first one by another part of the same article.
    """
    result_limit, excerpt_limit = (5, 1500) if stage2 else (MAX_RESULTS, MAX_EXCERPT)
    if deepen is not None:
        excerpt_limit = 1500
    source_types = _source_types(retriever)

    def attempt(text):
        evidence = retriever.search(text, language, limit=result_limit)
        ranked, assessments = rank_evidence(query, language, evidence, source_types=source_types,
                                            max_selected=result_limit)
        kept = list(zip(ranked, assessments))
        if select is not None:
            kept = select(kept)
        if deepen is not None and kept:
            kept = [(deepen(kept[0][0]), kept[0][1]), *kept[1:]]
        return (authorized_web_context(tuple(item for item, _ in kept), allowed_hosts=retriever.allowed_hosts,
                                       max_results=result_limit, max_excerpt=excerpt_limit),
                [info for _, info in kept])

    sources, assessments = attempt(query)
    if not sources:
        # Exactly one bounded second retrieval for Persian ZWNJ compounds,
        # only if the first search has no authorized, relevant evidence.
        # Never fall back to uncited model knowledge or arbitrary hosts.
        fallback_query = persian_fallback_search_text(query, language)
        if fallback_query is not None:
            sources, assessments = attempt(fallback_query)
    return sources, assessments


_QUOTE_LIMIT = 300              # same bound as the citation check and the stored message
_SENTENCE_END = re.compile(r"(?<=[^\W\d]{3})[.!?؟۔](?=\s|$)")
_OMITTED = "[…]"                # joins two parts of one article; never inside a displayed quote


def whole_quote(excerpt, quote):
    """The checked quote, extended to the end of its sentence, else to a word boundary.

    The model copies a fixed number of characters, which can end inside a word. The result is
    still an exact part of the same trusted excerpt and always contains the checked quote.
    """
    start = excerpt.find(quote)
    if start < 0 or not quote:
        return quote
    end = start + len(quote)
    limit = min(len(excerpt), start + _QUOTE_LIMIT)
    omitted = excerpt.find(_OMITTED, end)
    if omitted >= 0:
        limit = min(limit, omitted)
    sentence = _SENTENCE_END.search(excerpt, max(start, end - 1), limit)
    if sentence:
        return excerpt[start:sentence.end()]
    while end < limit and not excerpt[end].isspace():
        end += 1
    if end < len(excerpt) and not excerpt[end].isspace():
        return quote            # a word longer than the limit: keep what was checked
    return excerpt[start:end].rstrip()


def _log_unsourced(output, error):
    """Why a found source is not shown: a fixed word, never question, answer or page text."""
    if isinstance(output.get("sections"), list):
        cited = any(section.get("passage_ids") for section in output["sections"])
    else:
        cited = bool(output.get("citations"))
    _log.info("ai_sources_first unsourced reason=%s", type(error).__name__ if cited else "model_chose_none")


def _unsourced(output, language, max_answer_chars):
    """The already paid answer as an uncited one, or None if it is not usable as such."""
    from apps.ai_core.general_knowledge_runtime import validate_knowledge
    from apps.ai_core.sanitization import screen_and_redact as screen
    if not isinstance(output, dict):
        return None
    if isinstance(output.get("sections"), list):
        parts = []
        for section in output["sections"]:
            if not isinstance(section, dict):
                return None
            heading, text = section.get("heading"), section.get("text")
            if not isinstance(heading, str) or not isinstance(text, str):
                return None
            parts.append((f"### {heading.strip()}\n\n" if heading.strip() else "") + text.strip())
        answer = "\n\n".join(parts)
    else:
        answer = output.get("answer")
    try:
        answer = screen(answer, limit=max_answer_chars) if isinstance(answer, str) else ""
        return validate_knowledge({"answer": answer, "language": output.get("language")},
                                  language=language, max_answer_chars=max_answer_chars)
    except (UnsafePrompt, ProviderInvalidResponse):
        return None


def ask_global(question, fallback_language, *, actor, provider, retriever, enabled=False, prior_turns=(),
               search_question=None, max_answer_chars=1000, stage2=False, output_budget=None, found=None):
    if not enabled:
        raise GlobalUnsupported("Global AI disabled")
    if actor is None or not getattr(actor, "is_authenticated", False):
        raise GlobalUnsupported("actor not authenticated")
    from apps.ai_core.chat_input_budget import global_budget
    budget = global_budget()
    route = route_question(question, fallback_language)
    if route.kind == OFFICIAL_VORNEQ:
        result = dict(ask_grounded(question, route.language, actor=actor,
                                   provider=provider, enabled=True,
                                   max_answer_chars=max_answer_chars,
                                   input_budget=budget))
        result["route"] = OFFICIAL_VORNEQ
        return result
    if route.kind != GENERAL_PUBLIC:
        raise GlobalUnsupported(route.reason)
    language = route.language
    try:
        safe_question = budget.screen_question(question)
    except UnsafePrompt as exc:
        raise GlobalUnsupported("unsafe or over-budget question") from exc
    from apps.ai_core.general_knowledge_policy import general_knowledge_candidate
    if found is None and general_knowledge_candidate(question, fallback_language):
        if provider is None:
            raise ProviderUnavailable("no provider configured")
        from apps.ai_core.general_knowledge_runtime import ask_knowledge
        return ask_knowledge(question, language, provider=provider,
                             max_answer_chars=max_answer_chars, prior_turns=prior_turns)
    if found is not None:
        # CHAT-SOURCES-01: already retrieved, ranked and authorized for this request.
        sources, assessments = [dict(source) for source in found.sources], list(found.assessments)
        allow = getattr(type(provider), "allow_unsourced_fallback", None)
        if callable(allow):
            allow(provider)
    else:
        # ``search_question`` (context-aware follow-up retrieval) only changes what is
        # searched and ranked; the model still receives the user's real question and
        # all validation below still runs against the retrieved sources.
        try:
            query = search_text(search_question or question, language)
        except UnsafePrompt as exc:
            raise GlobalUnsupported("unsafe search query") from exc
        sources, assessments = collect_sources(query, language, retriever, stage2=stage2)
    if not sources:
        return _insufficient(language, GENERAL_PUBLIC)
    if provider is None:
        raise ProviderUnavailable("no provider configured")
    # Prior turns are context only; citations/numbers below are validated
    # exclusively against the current ``sources``.
    extra = {"prior_turns": tuple(prior_turns)} if prior_turns else {}
    if stage2:
        from apps.ai_core.engine.passages import split
        passages = split(sources)
        if not passages:
            return _insufficient(language, GENERAL_PUBLIC)
        with_passages = [
            {**source, "passages": [
                {"passage_id": p.passage_id, "text": p.text}
                for p in passages if p.source_id == source["source_id"]
            ]}
            for source in sources
        ]
        output = provider.generate(question=safe_question,
                                   language=language, sources=with_passages, mode="sectioned", **extra)
        try:
            result = validate_sectioned(output, passages=passages, sources=sources, language=language,
                                        question=question,
                                        max_chars=(output_budget.answer_chars if output_budget else max_answer_chars),
                                        **({"output_budget": output_budget} if output_budget else {}))
        except UNSUPPORTED_CLAIMS as exc:
            unsourced = _unsourced(output, language, max_answer_chars) if found is not None else None
            if unsourced is None:
                raise
            _log_unsourced(output, exc)
            return unsourced
    else:
        output = provider.generate(question=safe_question,
                                   language=language, sources=sources, **extra)
        try:
            result = validate_generated(output, sources=sources, language=language,
                                        max_answer_chars=max_answer_chars)
            # Keep the original quote and numeric-claim contract byte-for-byte.
            checked_quotes = {c["source_id"]: c["evidence_quote"] for c in output["citations"]}
            trusted = {s["source_id"]: s for s in sources}
            cited = [trusted[c["source_id"]]["excerpt"] for c in result["citations"]]
            if unsupported_numbers(result["answer"], cited, question):
                raise UnsupportedNumericClaim("answer contains numbers absent from cited evidence")
        except UNSUPPORTED_CLAIMS as exc:
            unsourced = _unsourced(output, language, max_answer_chars) if found is not None else None
            if unsourced is None:
                raise
            _log_unsourced(output, exc)
            return unsourced
        for citation in result["citations"]:
            source = trusted[citation["source_id"]]
            citation["evidence_quote"] = whole_quote(source["excerpt"], checked_quotes[citation["source_id"]])
            citation["publisher"] = source["publisher"]
            citation["retrieved_at"] = source["retrieved_at"]
            citation["source_class"] = "public_web"
    result["route"] = GENERAL_PUBLIC
    by_key = {a["source_key"]: a for a in assessments}
    result["evidence_assessment"] = {
        "score_semantics": SCORE_SEMANTICS,
        "sources_considered": len(sources),
        "providers": [{"name": n, "status": st} for n, st in getattr(retriever, "last_status", ())],
        "cited": [{k: by_key[c["source_key"]][k] for k in ("source_key", "relevance", "completeness", "score")}
                  for c in result["citations"] if c["source_key"] in by_key],
        "independent_verification": False,
    }
    return result


def _source_types(retriever):
    members = getattr(retriever, "retrievers", (retriever,))
    return {getattr(r, "name", ""): getattr(r, "source_type", "unknown") for r in members}
