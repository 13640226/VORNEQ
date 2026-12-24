"""I18N-01: no text marked for translation may be missing in German or Persian."""
import ast
import re
from collections import Counter
from pathlib import Path

from django.conf import settings
from django.test import SimpleTestCase

ROOT = Path(settings.BASE_DIR)
_TRANS = re.compile(r"""{%-?\s*trans(?:late)?\s+("[^"]+"|'[^']+')[^%]*%}|_\(("[^"]+")\)""")
_BLOCK = re.compile(r"{%\s*blocktrans(?:late)?\b([^%]*)%}(.*?){%\s*endblocktrans(?:late)?\s*%}", re.S)
_PLURAL = re.compile(r"{%\s*plural\s*%}")
_VARIABLE = re.compile(r"{{\s*([\w.]+)\s*}}")
_PLACEHOLDER = re.compile(r"%\(\w+\)s")


def catalog(language):
    """``[(msgid, [msgstr, …])]`` of the source catalog; compiled files are not in the repository."""
    entries, target = [], None
    text = (ROOT / "locale" / language / "LC_MESSAGES" / "django.po").read_text(encoding="utf-8")
    for line in text.splitlines():
        line = line.strip()
        match = re.match(r'(msgctxt|msgid_plural|msgid|msgstr(?:\[\d\])?)\s+(".*")$', line)
        if match:
            keyword, value = match[1], ast.literal_eval(match[2])
            if keyword == "msgid":
                entries.append([value, []])
            elif keyword.startswith("msgstr"):
                entries[-1][1].append(value)
            target = keyword
        elif line.startswith('"'):
            if target == "msgid":
                entries[-1][0] += ast.literal_eval(line)
            elif target.startswith("msgstr"):
                entries[-1][1][-1] += ast.literal_eval(line)
    return entries


def marked_texts():
    """``{text: file}`` of all fixed texts in templates and Python code."""
    found = {}
    for path in [*ROOT.glob("templates/**/*.html"), *ROOT.glob("apps/**/templates/**/*.html")]:
        source, name = path.read_text(encoding="utf-8"), str(path.relative_to(ROOT))
        for match in _TRANS.finditer(source):
            found[(match[1] or match[2])[1:-1]] = name
        for options, body in _BLOCK.findall(source):
            body = _PLURAL.split(body)[0]
            if "trimmed" in options:
                body = " ".join(line.strip() for line in body.strip().split("\n") if line.strip())
            found[_VARIABLE.sub(r"%(\1)s", body)] = name
    for path in [*ROOT.glob("apps/**/*.py"), *ROOT.glob("config/**/*.py")]:
        if "tests" in path.parts or "migrations" in path.parts:
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if (isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant)
                    and isinstance(node.args[0].value, str)
                    and getattr(node.func, "id", getattr(node.func, "attr", "")) in
                    ("_", "gettext", "gettext_lazy")):
                found[node.args[0].value] = str(path.relative_to(ROOT))
    return found


class CompleteTranslationTests(SimpleTestCase):
    def test_every_marked_text_is_translated(self):
        texts = marked_texts()
        self.assertGreater(len(texts), 700)     # the search itself must keep working
        for language in ("de", "fa"):
            done = {msgid for msgid, values in catalog(language) if values and all(values)}
            missing = {text: name for text, name in texts.items() if text not in done}
            self.assertEqual(missing, {}, f"Bitte in locale/{language}/LC_MESSAGES/django.po ergänzen")

    def test_placeholders_match_and_no_entry_is_doubled(self):
        for language in ("de", "fa"):
            entries = catalog(language)
            for msgid, values in entries[1:]:
                for value in values:
                    self.assertEqual(sorted(_PLACEHOLDER.findall(msgid)), sorted(_PLACEHOLDER.findall(value)), msgid)
            text = (ROOT / "locale" / language / "LC_MESSAGES" / "django.po").read_text(encoding="utf-8")
            if "msgctxt" not in text:
                self.assertEqual([m for m, n in Counter(m for m, _ in entries).items() if n > 1], [])
