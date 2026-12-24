"""CHAT-SOURCES-01: look for public sources first, answer from model knowledge otherwise.

``VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED`` alone sends EVERY general question straight to the
uncited knowledge route. With ``VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED`` on top of it, the
existing trusted retrieval is asked first:

* clearly relevant sources found  -> the existing grounded route (citations and quotes checked);
* nothing relevant, or search down -> the existing uncited route, labelled "without sources".

The decision is made BEFORE the model is called, so a question costs exactly one provider
call either way. This module never calls a model, never authorizes one and grants no access;
actor, ledger, quota, recovery and emergency-stop gates stay upstream and unchanged.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass, replace

from django.conf import settings

from apps.ai_core.engine.evidence_ranking import (_FOLLOWUP_PRONOUNS, _fa_evidence_forms, _matches, normalize_text,
                                                  search_keywords, terms)
from apps.ai_core.web_retrieval import RetrievalError, RetrievalRateLimited, clean_text

_log = logging.getLogger(__name__)

# Stricter than the 0.25 of the pure grounded route: there a weak match beats no answer,
# here a weak match would replace a useful answer with one about the wrong subject.
# With two keywords both must occur: "Himmel (planetar)" never mentions blue.
MIN_RELEVANCE = 0.6
MIN_TITLE_SHARE = 0.7           # share of the title's words that the question asks about
LEAD_CHARS = 120                # an article names its subject and synonyms at the very start
MAX_QUESTION_CHARS = 200        # longer texts are tasks or pasted material, not a lookup

# Tasks the public encyclopedia cannot answer: writing, translating, coding, editing.
# "What is Python?" stays a lookup; "sort a list in Python" does not.
_LANGUAGE_NAMES = r"(python|javascript|typescript|java|sql|php|html|css|bash|excel|django|react|c\+\+|c#)"
_TASK = re.compile(
    r"(?i)(```|[{};]\s*$|"
    r"\b(write|draft|translate|rewrite|rephrase|summari[sz]e|proofread|debug|refactor|brainstorm)\b|"
    r"\b(correct|compose|code)\s+(this|my|me|a|an|the)\b|"
    r"\b(schreib\w*|verfass\w*|formulier\w*|übersetz\w*|korrigier\w*|umschreib\w*|"
    r"programmier\w*|zusammenfass\w*)\b|\bfass\w*\b.*\bzusammen\b|"
    r"\b(in|with|using|mit)\s+" + _LANGUAGE_NAMES + r"(?!\w)|"
    r"(بنویس|ترجمه\s*کن|بازنویسی|ویرایش\s*کن|اصلاح\s*کن|شعر\s*(بگو|بساز)|داستان\s*(بگو|بساز)|"
    r"(در|با)\s*(پایتون|جاوااسکریپت|اکسل)))")
# Requests about the previous answer ("simpler", "an example", "the short version").
_ABOUT_PREVIOUS = re.compile(
    r"(?i)(\b(simpler|simply|shorter|longer|example|short version|summary|more detail|continue|go on|your answer)\b|"
    r"\b(einfacher|kürzer|ausführlicher|beispiel|kurzfassung|weiter|mehr dazu|genauer|ihre antwort|deine antwort)\b|"
    r"(ساده‌?\s?تر|کوتاه‌?\s?تر|بیشتر\s*توضیح|مثال|خلاصه|ادامه|جواب\s*قبلی|پاسخ\s*قبلی))")
# Words that ask for something about the subject but are not the subject. The public search
# requires every word, so "funktioniert Solarzelle" finds a watch instead of the article.
_NOT_SUBJECT = {
    "en": set("work works working cause causes caused happen happens occur occurs mean means have has had "
              "make makes made get gets call called tell me give name define definition meaning describe "
              "please someone people live lived".split()),
    "de": set("funktioniert funktionieren entsteht entstehen macht machen bedeutet bedeuten passiert geschieht "
              "heißt nennt man bitte erkläre erklären erklär beschreibe definition bedeutung lebte lebt gab "
              "viele viel hatte hatten war waren wurde wurden sein bin".split()),
    "fa": set("قرن قرنی زندگی میکرد میکرده میزیست سال سالی زمانی معنی معنای تعریف نام اسم کار".split()),
}
_DISAMBIGUATION = re.compile(r"(?i)\((begriffsklärung|disambiguation|ابهام[\u200c\s]?زدایی)\)")
# A list names the subject in its title but explains nothing about it.
_LIST = re.compile(r"(?i)^(liste\b|list of\b|lists of\b|فهرست\s)")
_QUALIFIER = re.compile(r"\s*\([^)]*\)\s*$")
_WEAK_PRONOUNS = {"it", "es"}   # mostly grammatical ("gibt es"), no reference to earlier turns


@dataclass(frozen=True)
class FoundSources:
    """Trusted, authorized sources of ONE request, ready for the grounded route."""

    sources: tuple
    assessments: tuple


def enabled() -> bool:
    return (getattr(settings, "VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED", False) is True
            and getattr(settings, "VORNEQ_AI_CHAT_SOURCES_FIRST_ENABLED", False) is True)


def is_lookup(question: str, language: str, *, has_history=False, search_question=None) -> bool:
    """True when a public encyclopedia could plausibly answer this question by itself."""
    text = " ".join(str(question).split())
    if not text or len(text) > MAX_QUESTION_CHARS or "\n" in str(question).strip() or _TASK.search(text):
        return False
    if not has_history or search_question:
        return True
    if _ABOUT_PREVIOUS.search(text):
        return False
    words = {w.replace("\u200c", "") for w in re.findall(r"[\w\u200c]+", normalize_text(text))}
    if words & (_FOLLOWUP_PRONOUNS.get(language, set()) - _WEAK_PRONOUNS):
        return False
    keywords = search_keywords(text, "fa").split() if language == "fa" else terms(text, language)
    return bool(keywords)


def subject(question: str, language: str) -> str:
    """The search text: only the words that name the subject (all words if none is left)."""
    words = search_keywords(question, "fa").split() if language == "fa" else terms(question, language)
    drop = _NOT_SUBJECT.get(language, set())
    return " ".join([w for w in words if w.replace("\u200c", "") not in drop] or words) or question


def _selector(query: str, language: str):
    """Keep sources ABOUT the subject; an article that merely mentions it is not enough."""
    asked = terms(query, language)

    def words(text):
        if language == "fa":
            return _fa_evidence_forms(text)
        return {w.replace("\u200c", "") for w in re.findall(r"[\w\u200c]+", normalize_text(text))}

    def title_share(title):
        parts = terms(title, language)
        hits = [p for p in parts if _matches(p, set(asked))
                or (language == "fa" and any(len(p) >= 2 and p in term for term in asked))]
        return len(hits) / len(parts) if parts else 0.0

    def select(pairs):
        about, exact = [], []
        for item, info in pairs:
            if (info["relevance"] < MIN_RELEVANCE or _DISAMBIGUATION.search(item.title)
                    or _LIST.search(item.title)):
                continue
            title = _QUALIFIER.sub("", item.title)
            named = all(_matches(term, words(title)) for term in asked)
            share = title_share(title)
            if named and share == 1.0 and title == item.title:
                exact.append((item, info))
            lead = words(item.excerpt[:LEAD_CHARS])
            if share >= MIN_TITLE_SHARE or all(_matches(term, lead) for term in asked):
                about.append((item, info))
        # The article itself beats its namesakes, films, lists and special cases.
        # Fewest words first: "Vaccine" before the band "The Vaccines".
        return sorted(exact, key=lambda pair: len(pair[0].title.split()))[:1] or about

    return select


def _deepener(question, query, language, retriever):
    """CHAT-SOURCES-04: for how/why questions, put the explaining passage before the introduction."""
    from apps.ai_core.engine.explanations import OMISSION, explaining_passage, kind
    from apps.ai_core.sanitization import UnsafePrompt, screen_and_redact
    asked = kind(question, language)
    if asked is None or not hasattr(retriever, "article_text"):
        return None

    def deepen(item):
        try:
            passage = clean_text(explaining_passage(retriever.article_text(item.source_key), subject=query,
                                                    language=language, asked=asked), 1000)
            if len(passage) < 80 or passage[:80] in item.excerpt:
                return item
            excerpt = passage + OMISSION + clean_text(item.excerpt, 400)
            if screen_and_redact(excerpt, limit=1500) != excerpt:
                return item
        except (RetrievalError, UnsafePrompt, ValueError):
            return item         # the introduction is still a usable source
        return replace(item, excerpt=excerpt)

    return deepen


def lookup(question: str, language: str, *, retriever_factory, stage2=False, has_history=False,
           search_question=None):
    """``(outcome, FoundSources | None)``; never raises for a search problem."""
    if not is_lookup(question, language, has_history=has_history, search_question=search_question):
        return "skipped", None
    from apps.ai_core.engine.global_grounded import collect_sources, search_text
    from apps.ai_core.sanitization import UnsafePrompt, screen_and_redact
    try:
        text = search_text(search_question or question, language)
        # Before the keywords are cut out: without its "@" an address would pass the
        # retriever's own check. The whole question must be free of personal data.
        if any("[REDACTED_" in screen_and_redact(part, limit=1000) for part in (question, text)):
            return "unavailable", None
        query = subject(text, language)
        retriever = retriever_factory()
        sources, assessments = collect_sources(query, language, retriever, stage2=stage2,
                                               select=_selector(query, language),
                                               deepen=_deepener(search_question or question, query, language, retriever))
        if sources and stage2:
            from apps.ai_core.engine.passages import split
            if not split(sources):
                sources = []
    except RetrievalRateLimited:
        return "rate_limited", None
    except (RetrievalError, UnsafePrompt, ValueError):
        # Personal data in the query, timeout, refused host, malformed evidence.
        return "unavailable", None
    return ("found", FoundSources(tuple(sources), tuple(assessments))) if sources else ("none", None)


def find(question: str, language: str, **options) -> FoundSources | None:
    """Sources clearly about the question, or None (also while the flag is off).

    Only a fixed outcome name is logged, never the question or page text.
    """
    if not enabled():
        return None
    outcome, found = lookup(question, language, **options)
    _log.log(logging.WARNING if outcome in ("unavailable", "rate_limited") else logging.INFO, "ai_sources_first outcome=%s", outcome)
    return found
