"""ARTICLES-01: a small, safe subset of Markdown for article texts.

Supported: ``##``/``###`` headings, ``-`` lists, ``|`` tables, paragraphs,
``**bold**``, ``[text](address)`` and a line break after ``\\``. Everything is escaped first, so HTML in the
text is shown as text; links only lead to https addresses or pages of this site.
"""
import re

from django.utils.html import escape, format_html, format_html_join
from django.utils.safestring import mark_safe

_INLINE = re.compile(r"\*\*(?P<bold>[^*\n]+)\*\*|\[(?P<text>[^\[\]\n]+)\]\((?P<href>[^()\s]+)\)")
_RULE = re.compile(r"^\|(\s*:?-{3,}:?\s*\|)+$")
_SAFE_HREF = re.compile(r"^(https://[^\s\\]+|/(?![/\\])[^\s\\]*)$")


def _inline(text):
    parts, position = [], 0
    for match in _INLINE.finditer(text):
        parts.append(escape(text[position:match.start()]))
        if match["bold"]:
            parts.append(format_html("<strong>{}</strong>", match["bold"]))
        elif _SAFE_HREF.match(match["href"]):
            parts.append(format_html('<a href="{}">{}</a>', match["href"], match["text"]))
        else:
            parts.append(escape(match[0]))
        position = match.end()
    parts.append(escape(text[position:]))
    return mark_safe("".join(parts))  # every part is escaped above


def _paragraph(lines):
    """Join lines; a backslash at the end of a line keeps the line break."""
    parts = []
    for index, line in enumerate(lines):
        last = index == len(lines) - 1
        if line.endswith("\\") and not last:
            parts.append(format_html("{}<br>", _inline(line[:-1].rstrip())))
        else:
            parts.append(format_html("{}{}", _inline(line), "" if last else " "))
    return mark_safe("".join(parts))  # every part is escaped above


def _cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _table(rows):
    head = body = ""
    if len(rows) > 1 and _RULE.match(rows[1]):
        head = format_html("<thead><tr>{}</tr></thead>", format_html_join(
            "", '<th scope="col">{}</th>', ((_inline(cell),) for cell in _cells(rows[0]))))
        rows = rows[2:]
    body = format_html_join("", "<tr>{}</tr>", (
        (format_html_join("", "<td>{}</td>", ((_inline(cell),) for cell in _cells(row))),)
        for row in rows))
    return format_html('<div class="article-page__table" tabindex="0"><table>{}<tbody>{}</tbody></table></div>',
                       head, body)


def _kind(line):
    if not line:
        return ""
    if line.startswith("### "):
        return "h3"
    if line.startswith("## "):
        return "h2"
    if line.startswith("- "):
        return "ul"
    if line.startswith("|") and line.endswith("|") and len(line) > 1:
        return "table"
    return "p"


def render_article(text):
    """Return safe HTML for one article text."""
    groups = []
    previous = ""
    for raw in (text or "").splitlines():
        line = raw.strip()
        kind = _kind(line)
        if kind and kind == previous and kind in ("p", "ul", "table"):
            groups[-1][1].append(line)
        elif kind:
            groups.append((kind, [line]))
        previous = kind
    html = []
    for kind, lines in groups:
        if kind in ("h2", "h3"):
            html.append(format_html("<{0}>{1}</{0}>", mark_safe(kind), _inline(lines[0].lstrip("#").strip())))
        elif kind == "ul":
            html.append(format_html("<ul>{}</ul>", format_html_join(
                "", "<li>{}</li>", ((_inline(line[2:].strip()),) for line in lines))))
        elif kind == "table":
            html.append(_table(lines))
        else:
            html.append(format_html("<p>{}</p>", _paragraph(lines)))
    return mark_safe("\n".join(html))  # built from escaped parts only
