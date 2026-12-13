"""Strict plain UTF-8 MusicXML subset; no DTD, ZIP, I/O or general XML tree."""
from xml.parsers import expat
from types import MappingProxyType
from .intake_types import (Rejected, Structure, require, MAX_XML_NODES,
    MAX_XML_DEPTH, MAX_XML_TEXT, MAX_XML_LEAF, MAX_NOTES, MAX_XML)

# Only a small score-partwise grammar. Unknown nodes/attributes fail closed.
ROOT = "score-partwise"
CHILDREN = MappingProxyType({
    ROOT: ("part-list","part"),
    "part-list": ("score-part",),
    "score-part": ("part-name",),
    "part": ("measure",),
    "measure": ("attributes","note"),
    "attributes": ("divisions","key","time"),
    "key": ("fifths",),
    "time": ("beats","beat-type"),
    "note": ("pitch","rest","duration"),
    "pitch": ("step","alter","octave"),
})
ATTRS = MappingProxyType({ROOT: ("version",), "score-part": ("id",), "part": ("id",), "measure": ("number",)})
LEAVES = frozenset(("part-name","divisions","fifths","beats","beat-type","step","alter","octave","duration","rest"))

def small_int(text,low,high):
    require(1 <= len(text) <= 8 and text.isascii(), "XML_NUMBER")
    body = text[1:] if text.startswith("-") else text
    require(bool(body) and body.isdigit(), "XML_NUMBER")
    v = int(text)
    require(low <= v <= high, "XML_NUMBER")
    return v

def part_id(value):
    require(1 <= len(value) <= 32 and value.isascii() and value[0].isalpha() and all(c.isalnum() or c in "_-" for c in value), "XML_PART_ID")
    return value

def scan(data):
    require(type(data) is bytes and 1 <= len(data) <= MAX_XML, "XML_SIZE_OR_TYPE")
    require(b"\x00" not in data, "XML_ENCODING")
    # Explicit UTF-8 parser; no alternate encoding or namespace support.
    parser = expat.ParserCreate("UTF-8")
    stack = []
    node_count = text_count = notes = parts = maximum = 0
    listed = set()
    visited = set()
    part = None
    root_done = False
    def forbidden(*args):
        raise Rejected("XML_FORBIDDEN_DECLARATION")
    def declaration(version,encoding,standalone):
        require(version == "1.0" and (encoding is None or encoding.lower() == "utf-8"), "XML_ENCODING")
    def start(tag,attrs):
        nonlocal node_count,part,parts
        node_count += 1
        require(node_count <= MAX_XML_NODES and len(stack) < MAX_XML_DEPTH, "XML_STRUCTURE_BUDGET")
        require(tag in CHILDREN or tag in LEAVES, "XML_ELEMENT")
        require(set(attrs) == set(ATTRS.get(tag,())), "XML_ATTRIBUTE")
        require(all(len(v) <= 40 and v.isascii() for v in attrs.values()), "XML_ATTRIBUTE")
        if not stack:
            require(not root_done and tag == ROOT and attrs["version"] in ("3.1","4.0"), "XML_ROOT")
        else:
            parent = stack[-1]
            require(tag in CHILDREN.get(parent[0],()), "XML_GRAMMAR")
            parent[2].append((tag,None))
            # Only repeated part, score-part, measure and note are allowed.
            if tag not in ("part","score-part","measure","note"):
                require(sum(k==tag for k,_ in parent[2]) == 1, "XML_DUPLICATE")
        if tag == "score-part":
            ident = part_id(attrs["id"])
            require(ident not in listed and len(listed)<16, "XML_PART_ID")
            listed.add(ident)
        elif tag == "part":
            ident = part_id(attrs["id"])
            require(ident in listed and ident not in visited, "XML_PART_ID")
            visited.add(ident);parts += 1
            part = {"measure":0,"division":None,"meter":None,"ticks":0,"used":0}
        elif tag == "measure":
            part["measure"] += 1
            require(part["measure"] <= 256 and small_int(attrs["number"],1,256)==part["measure"], "XML_MEASURE")
            part["used"] = 0
        stack.append([tag,attrs,[],""])
    def text(value):
        nonlocal text_count
        text_count += len(value)
        require(text_count <= MAX_XML_TEXT, "XML_TEXT_BUDGET")
        if not stack or stack[-1][0] not in LEAVES:
            require(not value.strip(), "XML_TEXT")
            return
        entry = stack[-1]
        require(len(entry[3])+len(value) <= MAX_XML_LEAF, "XML_LEAF_BUDGET")
        entry[3] += value
    def end(tag):
        nonlocal notes,maximum,root_done
        entry = stack.pop()
        require(entry[0]==tag, "XML_GRAMMAR")
        rows=entry[2];keys=tuple(k for k,_ in rows);value=entry[3].strip()
        if tag in LEAVES:
            require(not rows, "XML_GRAMMAR")
            if tag=="rest":require(not value,"XML_GRAMMAR")
            elif tag=="part-name":require(1<=len(value)<=40 and value.isascii() and all(32<=ord(c)<=126 for c in value),"XML_NAME")
            elif tag=="step":require(value in ("A","B","C","D","E","F","G"),"XML_PITCH")
            else:
                lo,hi={"divisions":(1,960),"fifths":(-7,7),"beats":(3,4),"beat-type":(4,4),"alter":(-1,1),"octave":(0,8),"duration":(1,3840)}[tag]
                value=small_int(value,lo,hi)
        elif tag=="pitch":
            require(keys in (("step","octave"),("step","alter","octave")),"XML_PITCH")
            d=dict(rows);pc={"C":0,"D":2,"E":4,"F":5,"G":7,"A":9,"B":11}[d["step"]]
            require(0<=12*(d["octave"]+1)+pc+d.get("alter",0)<=127,"XML_PITCH")
            value=True
        elif tag=="key":
            require(keys==("fifths",),"XML_GRAMMAR")
        elif tag=="time":
            require(keys==("beats","beat-type"),"XML_GRAMMAR");value=dict(rows)["beats"]
        elif tag=="attributes":
            require(keys in (("divisions","time"),("divisions","key","time")) and part["measure"]==1 and part["used"]==0 and part["division"] is None,"XML_ATTRIBUTES")
            d=dict(rows);part["division"]=d["divisions"];part["meter"]=d["time"]
        elif tag=="note":
            require(keys in (("pitch","duration"),("rest","duration")) and part["division"] is not None,"XML_NOTE")
            duration=dict(rows)["duration"]
            part["used"]+=duration
            require(part["used"]<=part["division"]*part["meter"],"XML_MEASURE_DURATION")
            if keys[0]=="pitch":
                notes+=1;require(notes<=MAX_NOTES,"XML_NOTE_BUDGET")
        elif tag=="measure":
            require(bool(rows) and "note" in keys and (keys[0]=="attributes" if part["measure"]==1 else "attributes" not in keys),"XML_MEASURE")
            require(part["used"]==part["division"]*part["meter"],"XML_MEASURE_DURATION")
            part["ticks"]+=part["used"]
        elif tag=="part":
            require(bool(rows) and all(k=="measure" for k in keys),"XML_PART")
            # Normalize summary time to 960 PPQ; refuse fractional ticks.
            require(part["ticks"]*960%part["division"]==0,"XML_DIVISION")
            maximum=max(maximum,part["ticks"]*960//part["division"])
        elif tag=="score-part":require(keys==("part-name",),"XML_PART")
        elif tag=="part-list":require(bool(rows) and all(k=="score-part" for k in keys),"XML_PART_LIST")
        elif tag==ROOT:
            require(len(keys)>=2 and keys[0]=="part-list" and all(k=="part" for k in keys[1:]) and visited==listed and notes>0,"XML_ROOT")
            root_done=True
        if stack:
            # Drop processed subtree; retain only bounded direct-child tag/leaf summary.
            stack[-1][2][-1]=(tag,value)
    parser.StartElementHandler=start
    parser.EndElementHandler=end
    parser.CharacterDataHandler=text
    parser.XmlDeclHandler=declaration
    parser.StartDoctypeDeclHandler=forbidden
    parser.EntityDeclHandler=forbidden
    parser.ExternalEntityRefHandler=forbidden
    parser.SkippedEntityHandler=forbidden
    parser.ProcessingInstructionHandler=forbidden
    parser.CommentHandler=forbidden
    parser.StartCdataSectionHandler=forbidden
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    try:
        # Fixed chunks; input cap enforced by admission before scan.
        for off in range(0,len(data),4096):
            parser.Parse(data[off:off+4096],False)
        parser.Parse(b"",True)
    except expat.ExpatError:
        raise Rejected("XML_SYNTAX") from None
    require(root_done and not stack,"XML_ROOT")
    return Structure("musicxml",parts,notes,node_count,maximum,960)
