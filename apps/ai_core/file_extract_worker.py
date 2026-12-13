"""Bounded local extraction process. No Django, credentials, network or rendering.

A deliberately restricted document subset. Resource limits are not an OS
security sandbox; production remains blocked pending a dedicated sandbox.
"""
import io
import json
import re
import sys
import warnings
import zipfile
import xml.etree.ElementTree as ET
from pathlib import PurePosixPath

MAX_INPUT = 4 * 1024 * 1024
MAX_EXPANDED = 16 * 1024 * 1024
MAX_PART = 4 * 1024 * 1024
MAX_PARTS = 256
MAX_SECTIONS = 200
MAX_TEXT = 60000  # UTF-8 bytes
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
CT = "{http://schemas.openxmlformats.org/package/2006/content-types}"
FORMATS = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
}


class Refused(ValueError):
    pass


def require(condition):
    if not condition:
        raise Refused("unsupported or unsafe file")


def xml(raw):
    # Only UTF-8 XML; no DTD/entity declarations or alternative encodings.
    text = raw.decode("utf-8-sig")
    require("\x00" not in text and not re.search(r"<!\s*(?:DOCTYPE|ENTITY)", text, re.I))
    require(not re.search(r"<\?xml[^>]*encoding\s*=\s*['\"](?!utf-8['\"])", text, re.I))
    return ET.fromstring(text)


def package(raw, kind):
    require(raw.startswith(b"PK\x03\x04"))
    result = {}
    total = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        entries = archive.infolist()
        require(0 < len(entries) <= MAX_PARTS)
        names = set()
        for item in entries:
            name = item.filename
            p = PurePosixPath(name)
            require(name and len(name) <= 200 and not p.is_absolute()
                    and "\\" not in name and ":" not in name
                    and all(x not in ("", ".", "..") for x in name.rstrip("/").split("/"))
                    and name.casefold() not in names and not (item.flag_bits & 1)
                    and (item.external_attr >> 16) & 0o170000 != 0o120000
                    and item.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED))
            names.add(name.casefold())
            if item.is_dir():
                continue
            require(item.file_size <= MAX_PART and
                    item.file_size <= 200 * max(item.compress_size, 1))
            total += item.file_size
            require(total <= MAX_EXPANDED)
            lowered = name.lower()
            require(not any(x in lowered for x in ("vbaproject","activex","embeddings/","externallinks/","customui/"))
                    and not lowered.endswith((".bin",".exe",".dll",".js",".vbs")))
            with archive.open(item) as f:
                data = f.read(MAX_PART+1)
            require(len(data) == item.file_size)
            if lowered.endswith((".xml",".rels")):
                root = xml(data)
                if lowered.endswith(".rels"):
                    require(root.tag == REL+"Relationships")
                    for rel in root:
                        target = rel.get("Target","")
                        require(rel.tag == REL+"Relationship"
                                and rel.get("TargetMode","Internal") == "Internal"
                                and ":" not in target and "\\" not in target
                                and not target.startswith("//"))
                result[name] = root
            else:
                # Reject binary parts rather than parse/render embedded media.
                require(lowered.endswith((".png",".jpeg",".jpg")))
    types = result.get("[Content_Types].xml")
    require(types is not None and types.tag == CT+"Types")
    expected = ("/word/document.xml", "application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml") if kind=="docx" else ("/xl/workbook.xml", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml")
    require(any((x.get("PartName"),x.get("ContentType"))==expected for x in types))
    require(not any("macroenabled" in x.get("ContentType","").lower() for x in types))
    return result


def docx(raw):
    parts = package(raw,"docx")
    root = parts.get("word/document.xml")
    require(root is not None and root.tag == W+"document")
    body = root.find(W+"body")
    require(body is not None)
    # Paragraphs in tables are retained in document order; no field evaluation.
    require(not any(n.tag in (W+"altChunk",W+"object",W+"fldSimple",W+"instrText") for n in body.iter()))
    for index,p in enumerate(body.iter(W+"p"),1):
        require(index <= MAX_SECTIONS)
        text = "".join(n.text or "" for n in p.iter(W+"t"))
        if text.strip():
            yield {"locator":f"paragraph:{index}","text":text}


def xlsx(raw):
    parts = package(raw,"xlsx")
    book, rels = parts.get("xl/workbook.xml"),parts.get("xl/_rels/workbook.xml.rels")
    require(book is not None and book.tag == S+"workbook" and rels is not None)
    require(not any(n.tag in (S+"externalReferences",S+"definedNames") for n in book))
    mapping = {}
    for rel in rels:
        if rel.get("Type","").endswith("/worksheet"):
            rid,target = rel.get("Id"),rel.get("Target","")
            require(rid and rid not in mapping)
            target = target.lstrip("/") if target.startswith("/") else "xl/"+target
            require(re.fullmatch(r"xl/worksheets/[A-Za-z0-9_-]+\.xml",target))
            mapping[rid]=target
    shared = parts.get("xl/sharedStrings.xml")
    strings = []
    if shared is not None:
        require(shared.tag == S+"sst")
        for item in shared:
            require(item.tag == S+"si" and len(strings)<10000)
            strings.append("".join(n.text or "" for n in item.iter(S+"t")))
    sheets = book.find(S+"sheets")
    require(sheets is not None and 1 <= len(sheets) <= 20)
    seen=set()
    count=0
    for sheet in sheets:
        name=sheet.get("name","")
        target=mapping.get(sheet.get(R+"id"))
        root=parts.get(target)
        require(sheet.tag==S+"sheet" and 1<=len(name)<=31 and not any(ord(c)<32 for c in name) and target not in seen
                and root is not None and root.tag==S+"worksheet")
        seen.add(target)
        data=root.find(S+"sheetData")
        require(data is not None)
        coordinates=set()
        for row in data:
            require(row.tag==S+"row")
            for c in row:
                count+=1
                require(count<=MAX_SECTIONS and c.tag==S+"c")
                addr=c.get("r","")
                require(re.fullmatch(r"[A-Z]{1,3}[1-9][0-9]{0,6}",addr) and addr not in coordinates)
                coordinates.add(addr)
                require(c.find(S+"f") is None)  # no formula/cached computation
                kind=c.get("t","n")
                value=c.findtext(S+"v",default="")
                if kind=="s":
                    require(re.fullmatch(r"[0-9]{1,5}",value) and int(value)<len(strings))
                    value=strings[int(value)]
                elif kind=="inlineStr":
                    inline=c.find(S+"is")
                    require(inline is not None)
                    value="".join(n.text or "" for n in inline.iter(S+"t"))
                else:
                    require(kind in ("n","b","str","e","d"))
                if value:
                    yield {"locator":f"sheet:{name}!{addr}","text":value}


def pdf(raw):
    from pypdf import PdfReader
    require(raw.startswith(b"%PDF-") and raw.rstrip().endswith(b"%%EOF"))
    reader=PdfReader(io.BytesIO(raw),strict=True)
    require(not reader.is_encrypted and 1<=len(reader.pages)<=40)
    root=reader.trailer["/Root"]
    require(not any(k in root for k in ("/Names","/OpenAction","/AA","/AcroForm","/Collection")))
    for index,page in enumerate(reader.pages,1):
        require(not any(k in page for k in ("/AA","/Annots")))
        text=page.extract_text()
        if text and text.strip():
            yield {"locator":f"page:{index}","text":text}


def image(raw,kind):
    from PIL import Image, ImageFile
    Image.MAX_IMAGE_PIXELS=8_000_000
    ImageFile.LOAD_TRUNCATED_IMAGES=False
    warnings.simplefilter("error",Image.DecompressionBombWarning)
    expected="PNG" if kind=="png" else "JPEG"
    with Image.open(io.BytesIO(raw)) as im:
        require(im.format==expected and getattr(im,"n_frames",1)==1 and
                0<im.width*im.height<=Image.MAX_IMAGE_PIXELS)
        im.verify()
    with Image.open(io.BytesIO(raw)) as im:
        im.load()
        # Metadata only; do not retain EXIF or claim OCR/visual comprehension.
        yield {"locator":"image:dimensions","text":f"{expected} {im.width} x {im.height} px"}


def extract(raw,kind):
    require(type(raw) is bytes and 0<len(raw)<=MAX_INPUT and kind in FORMATS)
    parts = {"pdf":pdf,"docx":docx,"xlsx":xlsx}.get(kind)
    rows=parts(raw) if parts else image(raw,kind)
    result=[]
    size=0
    for row in rows:
        locator=row["locator"]
        text=row["text"].replace("\r\n","\n").replace("\r","\n")
        # No NUL / unsupported control codes; preserve Unicode content.
        require(not any(ord(c)<32 and c not in "\t\n" for c in text))
        size+=len(text.encode("utf-8"))
        require(len(locator)<=160 and len(result)<MAX_SECTIONS and size<=MAX_TEXT)
        result.append({"locator":locator,"text":text})
    require(bool(result))
    return result


def main():
    import resource
    resource.setrlimit(resource.RLIMIT_AS,(384*1024*1024,)*2)
    resource.setrlimit(resource.RLIMIT_CPU,(4,4))
    resource.setrlimit(resource.RLIMIT_FSIZE,(256*1024,)*2)
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    try:
        require(len(sys.argv)==2)
        raw=sys.stdin.buffer.read(MAX_INPUT+1)
        result=extract(raw,sys.argv[1])
        sys.stdout.write(json.dumps(result,ensure_ascii=False,separators=(",",":")))
    except Exception:
        # Never disclose file content, parser errors or paths.
        return 2
    return 0


if __name__=="__main__":
    sys.exit(main())
