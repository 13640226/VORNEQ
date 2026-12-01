"""Portable lexical normalization for FA / DE / EN (SQLite and PostgreSQL).

* Unicode NFKC (also folds Arabic presentation forms) + case folding (sharp s -> ss).
* Persian: Arabic Yeh/Alef Maksura/Kaf -> Persian Yeh/Kaf, tatweel and harakat
  removed, Persian and Arabic-Indic digits -> ASCII digits.
* Zero-width non-joiner (Persian half-space) and other invisible joiners/marks are
  removed, so a word written with a half-space and the same word written without
  it produce one token. A word split by a full space remains two tokens
  (documented MVP limitation).

Code points are written with chr() on purpose: no invisible characters in source.
"""
import re
import unicodedata

MAX_QUERY_CHARS = 200
MAX_QUERY_TOKENS = 8
MIN_TOKEN_CHARS = 2

_DIACRITIC_RANGES = ((0x064B, 0x065F), (0x0670, 0x0670), (0x06D6, 0x06ED))
_DIACRITICS = re.compile("[" + "".join(f"{chr(a)}-{chr(b)}" for a, b in _DIACRITIC_RANGES) + "]")
_TOKEN = re.compile(r"\w+")
_MAP = {0x064A: 0x06CC, 0x0649: 0x06CC, 0x0643: 0x06A9}
_REMOVE = (0x0640, 0x200B, 0x200C, 0x200D, 0x200E, 0x200F, 0xFEFF)
_TABLE = {**_MAP, **{c: None for c in _REMOVE},
          **{0x06F0 + i: ord("0") + i for i in range(10)},
          **{0x0660 + i: ord("0") + i for i in range(10)}}


def normalize(text):
    text = unicodedata.normalize("NFKC", str(text or ""))
    text = _DIACRITICS.sub("", text.translate(_TABLE))
    return text.casefold()


def tokens(text, *, limit=None):
    out = []
    for token in _TOKEN.findall(normalize(text)):
        token = token.strip("_")
        if len(token) < MIN_TOKEN_CHARS or token in out:
            continue
        out.append(token)
        if limit is not None and len(out) >= limit:
            break
    return out


def search_text(text):
    """Space-padded token string; ' tok ' marks a whole-token match."""
    return " " + " ".join(tokens(text)) + " "


def query_tokens(query):
    return tokens(str(query or "")[:MAX_QUERY_CHARS], limit=MAX_QUERY_TOKENS)
