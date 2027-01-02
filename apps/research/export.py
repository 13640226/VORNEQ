"""One research project as JSON or Markdown, see section 10 of the design.

``collect`` asks the owning app again for every single object, at the moment of the
export. Nothing is stored: the result exists only in the response. An export is complete
or refused, never cut off.
"""
import json
import re
import unicodedata
from datetime import timezone as utc
from urllib.parse import urlsplit

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.db.models.functions import Length
from django.utils.encoding import iri_to_uri
from django.utils.translation import gettext as _

from apps.ai_core.chat_page import history_available_for
from apps.ai_core.conversations import repository as conversations
from apps.ai_core.models import AIMessage
from apps.documents.services import DocumentService

from .models import ProjectItem
from .services import OWNED, ResearchError, ResearchService

Kind = ProjectItem.Kind
FORMAT = "vorneq.research/1"


class TooLarge(ResearchError):
    """Nothing was exported."""


# -- collecting --------------------------------------------------------------

def _time(value):
    return value.astimezone(utc.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _source(raw):
    """Known fields of a stored chat source; anything unexpected is left out."""
    if not isinstance(raw, dict):
        return None
    source = {name: raw[name] for name in ("source_id", "title", "url", "publisher", "evidence_quote", "retrieved_at")
              if isinstance(raw.get(name), str) and raw[name]}
    if "url" in source:
        source["url"] = iri_to_uri(source["url"])
        if not _safe_url(source["url"]):
            del source["url"]
            source["url_refused"] = True
    passages = raw.get("passages")
    passages = [{"passage_id": p["passage_id"], "quote": p["quote"]}
                for p in (passages if isinstance(passages, list) else ())
                if isinstance(p, dict) and isinstance(p.get("passage_id"), str) and isinstance(p.get("quote"), str)]
    if passages:
        source["passages"] = passages
    return source or None


def _safe_url(url):
    """Only ordinary public web addresses: no scripts, no embedded sign-in, no odd characters."""
    if not re.fullmatch(r"https://[!#-;=?-\[\]_a-z~]{1,2000}", url):  # printable ASCII without " < > \ ^ ` { | }
        return False
    if re.search(r"(?i)%([01][0-9a-f]|7f|e2%80%a[a-e]|e2%81%a[6-9])", url):  # hidden controls that a reader would decode
        return False
    try:
        parts = urlsplit(url)
        return bool(parts.hostname) and parts.username is None and parts.password is None
    except ValueError:
        return False


def _messages(user, ids, limit):
    """{conversation id: messages}; stops reading as soon as the limit is passed."""
    found, size = {}, 0
    rows = conversations.owned_messages(user, ids).only("conversation_id", "role", "content", "status", "citations")
    for number, row in enumerate(rows.iterator(chunk_size=200), start=1):
        sources = [s for s in map(_source, row.citations if isinstance(row.citations, list) else ()) if s]
        size += len(row.content) + len(json.dumps(sources))
        if number > settings.VORNEQ_RESEARCH_MAX_EXPORT_MESSAGES or size > limit:
            raise TooLarge("messages")
        message = {"role": row.role, "complete": row.status == AIMessage.STATUS_COMPLETED, "content": row.content}
        if sources:
            message["sources"] = sources
        found.setdefault(str(row.conversation_id), []).append(message)
    return found


@transaction.atomic
def collect(*, user, project_id, texts):
    """The project as plain data. ``texts`` adds the contents to the list of entries."""
    limit = settings.VORNEQ_RESEARCH_MAX_EXPORT_BYTES
    project = ResearchService.locked(user=user, project_id=project_id)
    items = list(project.items.all())
    chats = texts and history_available_for(user)
    rows, messages, attachments = {}, {}, {}
    for kind in Kind.values:
        ids = [item.object_id for item in items if item.kind == kind]
        if not ids:
            continue
        own = OWNED[kind](user).select_related(None).filter(pk__in=ids)
        fields = ["pk", "title", "updated_at"]
        if texts and kind != Kind.CONVERSATION:
            # Asked before loading, so that a huge text never reaches the memory.
            if (own.aggregate(size=Sum(Length("content")))["size"] or 0) > limit:
                raise TooLarge(kind)
            fields.append("content")
        rows[kind] = {str(row.pk): row for row in own.only(*fields)}
        if chats and kind == Kind.CONVERSATION:
            messages = _messages(user, list(rows[kind]), limit)
            attachments = {str(pk): count for pk, count in
                           conversations.owned_attachment_counts(user, list(rows[kind])).items()}
    if texts:
        DocumentService.record_research_export(user=user, documents=rows.get(Kind.DOCUMENT, {}).values())

    entries = []
    for item in items:
        row = rows[item.kind].get(item.object_id)
        entry = {"kind": item.kind, "id": item.object_id, "available": row is not None,
                 "title": row.title if row else None, "comment": item.comment, "added_at": _time(item.added_at)}
        if row:
            entry["updated_at"] = _time(row.updated_at)
            if item.kind != Kind.CONVERSATION:
                if texts:
                    entry["content"] = row.content
            elif chats:
                entry["messages"] = messages.get(item.object_id, [])
                entry["attachments_not_included"] = attachments.get(item.object_id, 0)
            elif texts:
                entry["content_not_available"] = True
        entries.append(entry)
    return {
        "format": FORMAT,
        "project": {
            "id": str(project.pk), "title": project.title, "question": project.question,
            "revision": project.revision, "created_at": _time(project.created_at),
            "updated_at": _time(project.updated_at),
        },
        "texts_included": texts,
        "sources_checked": False,
        "entries": entries,
    }


def _finished(text):
    data = text.encode("utf-8")
    if len(data) > settings.VORNEQ_RESEARCH_MAX_EXPORT_BYTES:
        raise TooLarge("result")
    return data


def as_json(data):
    return _finished(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


# -- Markdown ----------------------------------------------------------------

_BIDI = re.compile("[\u202a-\u202e\u2066-\u2069]")  # can make a text look different from what it says
_ENTITIES = {"&": "&amp;", "<": "&lt;", ">": "&gt;"}


def _plain(text):
    text = re.sub(r"[\\`*_\[\]{}|~$]", r"\\\g<0>", text)
    text = re.sub(r"[&<>]", lambda m: _ENTITIES[m[0]], text)
    # Some programs make links of bare addresses and then show the backslashes of this function.
    text = re.sub(r"(?i)(https?|ftp)://", r"\1&#58;//", text)
    return re.sub(r"(?i)www\.", lambda m: m[0][:3] + "&#46;", text)


def _escape(line):
    """One line of somebody's text, which stays text in every Markdown program.

    Ordinary web addresses become links that show exactly where they lead.
    """
    line = _BIDI.sub(lambda m: f"(U+{ord(m[0]):04X})", line)
    line = "".join(" " if unicodedata.category(c) in ("Cc", "Zl", "Zp") else c for c in line).rstrip()
    text = line.lstrip(" ")
    indent = "\u00a0" * (len(line) - len(text))  # ordinary spaces could start a code block
    parts = re.split(r"(https://[!#-;=?-\[\]_a-z~]*[#-&*-+\-/-9=@-Z_a-z~])", text)
    text = "".join(f"<{part}>" if number % 2 and _safe_url(part) else _plain(part)
                   for number, part in enumerate(parts))
    text = re.sub(r"^([#+\-=:])", r"\\\1", text)
    return indent + re.sub(r"^(\d{1,9})([.)])", r"\1\\\2", text)


def _quote(text):
    """Somebody's text as a block of its own, set apart from the words of the export."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").strip("\n").split("\n")
    return "\n".join(f"> {_escape(line)}  " if line.strip() else ">" for line in lines)


def _source_lines(source):
    head = " – ".join(_escape(source[name]) for name in ("title", "publisher") if name in source)
    yield f"- **{_escape(source.get('source_id', '?'))}** {head}".rstrip()
    if "url" in source:
        yield f"  <{source['url']}>"
    elif source.get("url_refused"):
        yield f"  {_('The address is not a safe web address and was left out.')}"
    for quote in [source.get("evidence_quote"), *(p["quote"] for p in source.get("passages", ()))]:
        if quote:
            yield "  - „" + _escape(" ".join(quote.split())) + "“"


def as_markdown(data):
    """For reading, in the language of the page. JSON is the exact version."""
    project = data["project"]
    kinds = {Kind.DOCUMENT.value: _("Document"), Kind.NOTE.value: _("Note"), Kind.CONVERSATION.value: _("Chat")}
    blocks = [f"# {_escape(project['title'])}"]
    if project["question"]:
        blocks.append(_quote(project["question"]))
    blocks.append(f"- {_('Project')}: `{project['id']}`\n- {_('Version')}: {project['revision']}\n"
                  f"- {_('Updated')}: {project['updated_at']}\n- {_('Format')}: `{data['format']}`")
    blocks.append(f"## {_('Collection')} ({len(data['entries'])})")
    for number, entry in enumerate(data["entries"], start=1):
        title = _escape(entry["title"]) if entry["available"] else _("No longer available")
        blocks.append(f"### {number}. {kinds[entry['kind']]}: {title}")
        facts = [f"- ID: `{entry['id']}`"]
        if entry["available"]:
            facts.append(f"- {_('Updated')}: {entry['updated_at']}")
        if entry["comment"]:
            facts.append(f"- {_('Comment')}: {_escape(entry['comment'])}")
        if entry.get("attachments_not_included"):
            facts.append(f"- {_('Attached files, not included')}: {entry['attachments_not_included']}")
        if entry.get("content_not_available"):
            facts.append(f"- {_('The chat is not available at the moment; its messages are missing here.')}")
        blocks.append("\n".join(facts))
        if entry.get("content"):
            blocks.append(_quote(entry["content"]))
        for message in entry.get("messages", ()):
            who = _("You") if message["role"] == AIMessage.ROLE_USER else _("AI answer, not checked")
            if not message["complete"]:
                who += f" – {_('incomplete')}"
            blocks.append(f"#### {who}")
            if message["content"]:
                blocks.append(_quote(message["content"]))
            if message.get("sources"):
                blocks.append(f"{_('Sources named in this chat:')}\n\n"
                              + "\n".join(line for source in message["sources"] for line in _source_lines(source)))
    return _finished("\n\n".join(blocks) + "\n")
