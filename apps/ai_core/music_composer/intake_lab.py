"""Synthetic bytes-only admission. No paths, storage, upload route or publication."""
import hashlib
from . import intake_midi, intake_xml
from .intake_types import LabReceipt, Rejected, MAX_INPUT, MAX_XML

def inspect_synthetic(data, format_hint):
    # No disk/network access. Oversize or wrong types are not hashed.
    if type(data) is not bytes:
        return LabReceipt("QUARANTINED","INPUT_TYPE",0,None,None)
    size=len(data)
    if not 1<=size<=MAX_INPUT:
        return LabReceipt("QUARANTINED","INPUT_SIZE",size,None,None)
    digest=hashlib.sha256(data).hexdigest()
    if data.startswith((b"PK",b"\x1f\x8b")):
        return LabReceipt("QUARANTINED","ARCHIVE_DISABLED",size,digest,None)
    if type(format_hint) is not str or format_hint not in ("midi","musicxml"):
        return LabReceipt("QUARANTINED","FORMAT_DISABLED",size,digest,None)
    if format_hint=="musicxml" and size>MAX_XML:
        return LabReceipt("QUARANTINED","XML_SIZE",size,digest,None)
    try:
        structure=(intake_midi.scan(data) if format_hint=="midi" else intake_xml.scan(data))
    except Rejected as e:
        return LabReceipt("QUARANTINED",str(e),size,digest,None)
    return LabReceipt("LAB_VALIDATED","STRUCTURE_ONLY",size,digest,structure)
