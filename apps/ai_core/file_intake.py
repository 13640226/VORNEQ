"""Private, development-only attachment extraction. Never dispatches to AI."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unicodedata

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction

from .conversations import repository
from .file_extract_worker import FORMATS, MAX_INPUT, MAX_TEXT, MAX_SECTIONS
from .models import AIConversationAttachment
from .staging_policy import hosted_runtime

MAX_PER_CONVERSATION=8
MAX_PER_OWNER=40
MAX_OUTPUT=256*1024


class IntakeRefused(ValueError):
    pass


class IntakeLimit(IntakeRefused):
    pass


def enabled():
    return (getattr(settings,"VORNEQ_AI_FILE_INTAKE_ENABLED",False) is True
            and settings.VORNEQ_ENV=="development" and not hosted_runtime()
            and settings.DEBUG and sys.platform=="linux" and os.geteuid()!=0)


def filename_kind(filename,mime):
    if type(filename) is not str or not 1<=len(filename)<=160:
        raise IntakeRefused("invalid file")
    filename=unicodedata.normalize("NFC",filename)
    if (filename!=filename.strip() or any(c in filename for c in "/\\:")
            or any(unicodedata.category(c).startswith("C") for c in filename)
            or "." not in filename):
        raise IntakeRefused("invalid file")
    kind=filename.rsplit(".",1)[1].lower()
    if FORMATS.get(kind)!=mime or kind not in FORMATS:
        raise IntakeRefused("unsupported file type")
    return filename,kind


def _validate_rows(rows):
    if type(rows) is not list or not 1<=len(rows)<=MAX_SECTIONS:
        raise IntakeRefused("invalid extraction")
    seen=set()
    size=0
    for row in rows:
        if (type(row) is not dict or set(row)!={"locator","text"}
                or type(row["locator"]) is not str or not 1<=len(row["locator"])<=160
                or row["locator"] in seen or type(row["text"]) is not str
                or not row["text"].strip()
                or any(ord(c)<32 and c not in "\t\n" for c in row["text"])):
            raise IntakeRefused("invalid extraction")
        seen.add(row["locator"])
        size+=len(row["text"].encode("utf-8"))
    if size>MAX_TEXT:
        raise IntakeRefused("extraction too large")
    return rows


def extract(raw,kind):
    if not enabled() or type(raw) is not bytes or not 0<len(raw)<=MAX_INPUT or kind not in FORMATS:
        raise IntakeRefused("file intake unavailable")
    worker=Path(__file__).with_name("file_extract_worker.py").resolve()
    # Trusted local dev operator only. Isolated Python mode, empty environment,
    # temporary working directory, no shell and bounded regular-file output.
    try:
        with tempfile.TemporaryDirectory() as work, tempfile.TemporaryFile() as output:
            result=subprocess.run([sys.executable,"-I",str(worker),kind],input=raw,
                                  stdout=output,stderr=subprocess.DEVNULL,
                                  cwd=work,env={"LANG":"C.UTF-8"},timeout=8,check=False)
            if result.returncode:
                raise IntakeRefused("file refused or no extractable content")
            output.seek(0)
            data=output.read(MAX_OUTPUT+1)
            if len(data)>MAX_OUTPUT:
                raise IntakeRefused("extraction too large")
            return _validate_rows(json.loads(data))
    except (OSError,ValueError,TypeError,subprocess.TimeoutExpired,UnicodeError,RecursionError):
        raise IntakeRefused("file refused or extraction unavailable") from None


def _check_quota(owner,conv):
    if conv.archived_at is not None:
        raise IntakeRefused("archived conversation")
    qs=AIConversationAttachment.objects
    if (qs.filter(conversation_id=conv.pk).count()>=MAX_PER_CONVERSATION or
            qs.filter(conversation__owner_id=owner.pk).count()>=MAX_PER_OWNER):
        raise IntakeLimit("attachment limit")


def add(owner,conversation_id,filename,mime,raw):
    if not enabled():
        raise IntakeRefused("file intake unavailable")
    conv=repository.get_conversation(owner,conversation_id)
    _check_quota(owner,conv)
    filename,kind=filename_kind(filename,mime)
    rows=extract(raw,kind)
    with transaction.atomic():
        # Serialize owner quota checks across conversations on PostgreSQL.
        if not get_user_model().objects.select_for_update().filter(pk=owner.pk,is_active=True).first():
            raise repository.ConversationNotFound("owner unavailable")
        conv=repository.get_conversation(owner,conversation_id,for_update=True)
        _check_quota(owner,conv)
        return AIConversationAttachment.objects.create(
            conversation=conv,filename=filename,mime_type=mime,byte_size=len(raw),
            sha256=hashlib.sha256(raw).hexdigest(),sections=rows,
            extraction_kind="image_metadata" if kind in ("png","jpg","jpeg") else "text")


def metadata(row,*,content=False):
    data={"id":str(row.pk),"filename":row.filename,"mime_type":row.mime_type,
          "byte_size":row.byte_size,"sha256":row.sha256,
          "extraction_kind":row.extraction_kind,"section_count":len(row.sections),
          "created_at":row.created_at.isoformat(),"provider_sent":False}
    if content:
        data["sections"]=row.sections
    return data


def list_for(owner,conversation_id,*,content=False,include_deleted=False):
    conv=repository.get_conversation(owner,conversation_id,include_deleted=include_deleted)
    return [metadata(row,content=content) for row in conv.attachments.order_by("created_at","id")[:MAX_PER_CONVERSATION]]


def get(owner,conversation_id,attachment_id,*,delete=False):
    with transaction.atomic():
        conv=repository.get_conversation(owner,conversation_id,for_update=delete)
        try:
            row=conv.attachments.get(pk=attachment_id)
        except AIConversationAttachment.DoesNotExist:
            raise repository.ConversationNotFound("attachment not found") from None
        if delete:
            row.delete()
            return {"deleted":True}
        return metadata(row,content=True)


LABELS = {
    "en": {"title":"Private files (lab)", "notice":"PDF, DOCX, XLSX, PNG or JPEG up to 4 MiB. Only extracted content is stored. Images: dimensions only. No AI provider receives files.",
           "choose":"Choose file", "upload":"Extract and attach", "inspect":"Inspect", "remove":"Remove",
           "error":"File refused or unavailable.", "empty":"No attached files.", "working":"Extracting…"},
    "de": {"title":"Private Dateien (Labor)", "notice":"PDF, DOCX, XLSX, PNG oder JPEG bis 4 MiB. Nur extrahierte Inhalte werden gespeichert. Bilder: nur Abmessungen. Keine Übermittlung an KI-Anbieter.",
           "choose":"Datei auswählen", "upload":"Extrahieren und anhängen", "inspect":"Ansehen", "remove":"Entfernen",
           "error":"Datei abgelehnt oder nicht verfügbar.", "empty":"Keine Dateien angehängt.", "working":"Wird extrahiert…"},
    "fa": {"title":"فایل‌های خصوصی (آزمایشگاه)", "notice":"PDF، Word، Excel، PNG یا JPEG تا ۴ مگابایت. فقط محتوای استخراج‌شده ذخیره می‌شود. تصاویر: فقط ابعاد. هیچ فایلی به ارائه‌دهنده هوش مصنوعی ارسال نمی‌شود.",
           "choose":"انتخاب فایل", "upload":"استخراج و پیوست", "inspect":"مشاهده", "remove":"حذف",
           "error":"فایل رد شد یا در دسترس نیست.", "empty":"فایلی پیوست نشده است.", "working":"در حال استخراج…"},
}
