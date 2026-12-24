"""CHAT-SOURCES-04: find the passage of an article that EXPLAINS the subject.

The introduction of an encyclopedia article defines its subject ("A solar cell converts
light into electricity"). "How does it work?" and "Why does it happen?" are answered further
down. This module only selects existing text by fixed words; it calls nothing and never
rewrites a sentence. Finding nothing is normal and keeps the introduction.
"""
from __future__ import annotations

import re

from apps.ai_core.engine.evidence_ranking import normalize_text

MIN_PARAGRAPH = 80
MAX_PASSAGE = 1000
MIN_SCORE = 2
OMISSION = " […] "

_COUNTING = (r"(?!\s+(viele?|hoch|alt|lang|lange|groß|weit|schwer|oft|teuer|spät|tief|schnell|warm|heiß|kalt|"
             r"heißt|heißen|nennt|lautet|many|much|old|long|big|large|far|heavy|often|tall|high|deep|fast|hot|cold)\b)")
_QUESTION = {
    "de": (re.compile(r"(?i)\b(warum|weshalb|wieso|wodurch|ursachen?|woran\s+liegt)\b"),
           re.compile(r"(?i)^\W*wie\b" + _COUNTING)),
    "en": (re.compile(r"(?i)\b(why|what\s+causes?|what\s+caused|causes?\s+of|reasons?\s+for)\b"),
           re.compile(r"(?i)^\W*how\b" + _COUNTING)),
    "fa": (re.compile(r"(چرا|علت|دلیل)"),
           re.compile(r"(چگونه|چطور|چه\s*طور)")),
}
# Beginnings of words. Headings are the strongest sign, then the wording of the paragraph.
_HEADING = {
    "de": {"why": "ursache entsteh erklärung grund gründe physikal herkunft mechanism",
           "how": "funktion prinzip wirkungsweise arbeitsweise wirkprinzip mechanism ablauf entsteh grundlage physikal prozess"},
    "en": {"why": "cause explanation origin mechanism reason physic theory",
           "how": "function principle mechanism operation working works how process formation theory physic overview"},
    "fa": {"why": "علت دلیل دلایل عوامل چرایی توضیح پیدایش سازوکار",
           "how": "عملکرد سازوکار مکانیسم مکانیزم کارکرد نحوه اصول چگونگی فرایند فرآیند شیوه پیدایش اساس"},
}
_WORDING = {
    "de": {"why": "weil ursache verursach dadurch deshalb daher grund aufgrund geneigt neigung führt entsteh",
           "how": "prinzip funktion entsteh erzeug dadurch wodurch führt trenn wandel wirk bewirk"},
    "en": {"why": "because cause due result therefore reason tilt lead",
           "how": "principle work generat produc absorb convert result when creat separat process"},
    "fa": {"why": "زیرا چون علت دلیل باعث سبب درنتیجه نتیجه",
           "how": "تولید ایجاد تبدیل باعث سبب هنگامی اساس جذب جدا"},
}
_NOT_HERE = re.compile(
    r"(?i)^(literatur|weblinks|einzelnachweise|siehe auch|geschicht|chronolog|normen|references|see also|external|further|"
    r"notes|bibliography|history|etymolog|name|wirtschaft|market|cost|kosten|منابع|پانویس|پیوند|جستارهای|تاریخ|"
    r"ریشه|نگارخانه|واژه)")
_MARKUP = re.compile(r"\\displaystyle|\{\\|\\frac|[{}]{2}")
_HEADING_LINE = re.compile(r"^(={2,6})\s*(.+?)\s*\1$")


def kind(question: str, language: str) -> str | None:
    """"why", "how" or None: does the question ask for an explanation?"""
    if language not in _QUESTION:
        return None
    text = " ".join(str(question).replace("\u200c", " ").split())
    why, how = _QUESTION[language]
    return "why" if why.search(text) else "how" if how.search(text) else None


def _words(text):
    return [w.replace("\u200c", "") for w in re.findall(r"[\w\u200c]+", normalize_text(text))]


def _hits(text, beginnings):
    words = _words(text)
    return sum(any(word.startswith(start) for word in words) for start in beginnings.split())


def _paragraphs(text):
    """``(top heading, headings, paragraph)`` of the article body without its introduction."""
    headings, result = {}, []
    for line in text.split("\n"):
        line = line.strip()
        found = _HEADING_LINE.match(line)
        if found:
            level = len(found[1])
            headings = {k: v for k, v in headings.items() if k < level}
            headings[level] = found[2]
        elif len(line) >= MIN_PARAGRAPH and headings and not _MARKUP.search(line):
            path = tuple(headings[k] for k in sorted(headings))
            if not any(_NOT_HERE.match(normalize_text(h)) for h in path):
                result.append((path, line))
    return result


def explaining_passage(text: str, *, subject: str, language: str, asked: str) -> str:
    """The beginning of the section that explains the subject, or "" when no heading says so.

    Wording alone is not enough: in real articles "process" and "result" also occur in
    licensing or history. A section is read from its start, never from the middle.
    """
    sections = []
    for path, paragraph in _paragraphs(text):
        if sections and sections[-1][0] == path:
            sections[-1][1].append(paragraph)
        else:
            sections.append((path, [paragraph]))
    subject_words = [w for w in _words(subject) if len(w) > 2]
    best, best_score = "", 0
    for path, paragraphs in sections:
        if not _heading_explains(" ".join(path), language, asked):
            continue
        chosen = ""
        for paragraph in paragraphs:
            if len(chosen) >= MAX_PASSAGE:
                break
            chosen = (chosen + " " + paragraph).strip()
        about = any(word.startswith(s[:max(4, len(s) - 2)]) for word in _words(chosen) for s in subject_words)
        score = min(3, _hits(chosen, _WORDING[language][asked])) + (1 if about else 0)
        if score > best_score:          # the first of equals: articles go from basic to special
            best, best_score = chosen, score
    if best_score < MIN_SCORE:
        return ""
    if len(best) > MAX_PASSAGE:
        cut = best[:MAX_PASSAGE]
        end = max(cut.rfind(mark) for mark in (". ", "! ", "؟ ", "? "))
        best = cut[:end + 1] if end > MAX_PASSAGE // 3 else cut[:cut.rfind(" ")]
    return best.strip()


def _heading_explains(heading, language, asked):
    beginnings = _HEADING[language][asked].split()
    # German compounds carry the word at the end ("Regenbogenentstehung").
    inside = language == "de" and any(len(b) > 5 and b in word for word in _words(heading) for b in beginnings)
    return inside or _hits(heading, " ".join(beginnings)) > 0
