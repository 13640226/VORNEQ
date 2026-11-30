"""Private file intake and parser regression; real local subprocess, no provider."""
import io
import os
import sys
import uuid
import zipfile
from urllib.parse import quote
from unittest import skipUnless
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, SimpleTestCase, override_settings
from django.urls import reverse
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, DecodedStreamObject

from apps.ai_core import file_intake as intake, file_extract_worker as worker
from apps.ai_core.conversations import service
from apps.ai_core.models import AIConversationAttachment
from apps.ai_core.tests.test_conversations_v1 import CONV

ON=dict(CONV,VORNEQ_AI_FILE_INTAKE_ENABLED=True,DEBUG=True)
LINUX_LAB=sys.platform=="linux" and os.geteuid()!=0
W="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
S="http://schemas.openxmlformats.org/spreadsheetml/2006/main"
R="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
REL="http://schemas.openxmlformats.org/package/2006/relationships"
CT="http://schemas.openxmlformats.org/package/2006/content-types"


def zipped(parts):
    out=io.BytesIO()
    with zipfile.ZipFile(out,"w",compression=zipfile.ZIP_DEFLATED) as z:
        for name,value in parts.items():
            z.writestr(name,value)
    return out.getvalue()


def doc_parts(text="سلام Welt", body=None):
    return {"[Content_Types].xml":f'<Types xmlns="{CT}"><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>',
            "word/document.xml":f'<w:document xmlns:w="{W}"><w:body>{body if body is not None else f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"}</w:body></w:document>'}


def sheet_parts(formula=False):
    cell='<c r="B2"><f>1+2</f><v>3</v></c>' if formula else '<c r="B2"><v>42</v></c>'
    return {"[Content_Types].xml":f'<Types xmlns="{CT}"><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/></Types>',
            "xl/workbook.xml":f'<workbook xmlns="{S}" xmlns:r="{R}"><sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets></workbook>',
            "xl/_rels/workbook.xml.rels":f'<Relationships xmlns="{REL}"><Relationship Id="rId1" Type="{R}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>',
            "xl/sharedStrings.xml":f'<sst xmlns="{S}"><si><t>Persian سلام</t></si></sst>',
            "xl/worksheets/sheet1.xml":f'<worksheet xmlns="{S}"><sheetData><row r="2"><c r="A2" t="s"><v>0</v></c>{cell}<c r="C2" t="inlineStr"><is><t>Welt</t></is></c></row></sheetData></worksheet>'}


def pdf_bytes(encrypt=False):
    writer=PdfWriter()
    page=writer.add_blank_page(width=200,height=200)
    font=DictionaryObject({NameObject("/Type"):NameObject("/Font"),NameObject("/Subtype"):NameObject("/Type1"),NameObject("/BaseFont"):NameObject("/Helvetica")})
    page[NameObject("/Resources")]=DictionaryObject({NameObject("/Font"):DictionaryObject({NameObject("/F1"):writer._add_object(font)})})
    stream=DecodedStreamObject()
    stream.set_data(b"BT /F1 12 Tf 10 100 Td (VORNEQ PDF) Tj ET")
    page[NameObject("/Contents")]=writer._add_object(stream)
    if encrypt:
        writer.encrypt("fixture")
    out=io.BytesIO()
    writer.write(out)
    return out.getvalue()


def image_bytes(kind="PNG"):
    out=io.BytesIO()
    Image.new("RGB",(20,10),(10,20,30)).save(out,format=kind)
    return out.getvalue()


@skipUnless(LINUX_LAB,"non-root Linux parser sandbox rehearsal required")
@override_settings(**ON)
class ExtractionTests(SimpleTestCase):
    def test_real_pdf_page(self):
        rows=intake.extract(pdf_bytes(),"pdf")
        self.assertEqual(rows[0]["locator"],"page:1")
        self.assertIn("VORNEQ PDF",rows[0]["text"])

    def test_real_word_unicode_and_tables(self):
        body='<w:p><w:r><w:t>سلام Welt</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>cell</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
        self.assertEqual(intake.extract(zipped(doc_parts(body=body)),"docx"),
                         [{"locator":"paragraph:1","text":"سلام Welt"},{"locator":"paragraph:2","text":"cell"}])

    def test_real_excel_cells_and_strings(self):
        self.assertEqual(intake.extract(zipped(sheet_parts()),"xlsx"),
                         [{"locator":"sheet:Data!A2","text":"Persian سلام"},{"locator":"sheet:Data!B2","text":"42"},{"locator":"sheet:Data!C2","text":"Welt"}])

    def test_images_only_metadata(self):
        for kind,name in (("png","PNG"),("jpg","JPEG")):
            self.assertEqual(intake.extract(image_bytes(name),kind),
                             [{"locator":"image:dimensions","text":f"{name} 20 x 10 px"}])

    def test_reject_mismatch_corruption_encryption_formula(self):
        for raw,kind in ((b"not a pdf","pdf"),(pdf_bytes(True),"pdf"),
                         (image_bytes(),"jpg"),(zipped(doc_parts()),"xlsx"),
                         (zipped(sheet_parts(True)),"xlsx"),(image_bytes()[:30],"png")):
            with self.subTest(kind=kind), self.assertRaises(intake.IntakeRefused):
                intake.extract(raw,kind)

    def test_archive_attacks(self):
        for name,value in (("../outside.xml","<x/>"),("word/vbaProject.bin",b"macro"),
                           ("word/embeddings/evil.bin",b"x"),("word/_rels/document.xml.rels",
                            f'<Relationships xmlns="{REL}"><Relationship Id="x" TargetMode="External" Target="https://invalid.example"/></Relationships>'),
                           ("word/evil.xml",'<!DOCTYPE x [<!ENTITY z "secret">]><x>&z;</x>'),
                           ("word/bomb.xml",b"x"*500000)):
            parts=doc_parts()
            parts[name]=value
            with self.subTest(name=name), self.assertRaises(intake.IntakeRefused):
                intake.extract(zipped(parts),"docx")

    def test_resource_and_text_limits(self):
        with self.assertRaises(intake.IntakeRefused):
            intake.extract(b"x"*(worker.MAX_INPUT+1),"pdf")
        with self.assertRaises(intake.IntakeRefused):
            intake.extract(zipped(doc_parts(text="x"*61000)),"docx")
        with patch("apps.ai_core.file_intake.subprocess.run",side_effect=__import__("subprocess").TimeoutExpired("fixture",8)):
            with self.assertRaises(intake.IntakeRefused):
                intake.extract(pdf_bytes(),"pdf")

    def test_filename_mime_policy(self):
        for name,mime in (("../x.pdf","application/pdf"),("x.pdf","image/png"),
                          ("x.docm",worker.FORMATS["docx"]),("x\x00.pdf","application/pdf"),
                          ("x.svg","image/svg+xml")):
            with self.assertRaises(intake.IntakeRefused):
                intake.filename_kind(name,mime)


@skipUnless(LINUX_LAB,"non-root Linux parser sandbox rehearsal required")
@override_settings(**ON)
class AttachmentApiTests(TestCase):
    def setUp(self):
        self.owner=get_user_model().objects.create_user(username="attachment-owner")
        self.other=get_user_model().objects.create_user(username="attachment-other")
        self.client.force_login(self.owner)
        self.conv=service.create(self.owner,title="private")
        self.other_conv=service.create(self.other,title="other")
        self.url=reverse("ai_core:conversation-attachments",args=[self.conv.pk])
        self.raw=zipped(doc_parts())
        self.name="خصوصی.docx"

    def upload(self,client=None,url=None,raw=None,name=None,mime=None,**extra):
        return (client or self.client).generic("POST",url or self.url,
            self.raw if raw is None else raw,content_type=mime or worker.FORMATS["docx"],
            HTTP_X_VORNEQ_FILENAME=quote(name or self.name),**extra)

    def detail(self,r,conv=None):
        return reverse("ai_core:conversation-attachment",args=[(conv or self.conv).pk,r.json()["attachment"]["id"]])

    def test_upload_list_read_export_and_delete(self):
        with patch("apps.ai_core.views_global.paid_text_provider") as provider:
            reply=self.upload()
            self.assertEqual(reply.status_code,201,reply.content)
            row=AIConversationAttachment.objects.get()
            self.assertEqual(row.filename,self.name)
            self.assertEqual(row.conversation_id,self.conv.pk)
            self.assertFalse(reply.json()["attachment"]["provider_sent"])
            listing=self.client.get(self.url)
            self.assertEqual(listing.status_code,200)
            self.assertIn("no-store",listing["Cache-Control"])
            self.assertNotIn("sections",listing.json()["attachments"][0])
            detail=self.detail(reply)
            self.assertEqual(self.client.get(detail).json()["sections"],row.sections)
            export=self.client.get(reverse("ai_core:conversation-export",args=[self.conv.pk])).json()
            self.assertEqual(export["attachments"][0]["sections"],row.sections)
            self.assertEqual(self.client.delete(detail).status_code,200)
            self.assertFalse(AIConversationAttachment.objects.exists())
            provider.assert_not_called()

    def test_cross_owner_and_cross_conversation_before_parser(self):
        r=self.upload()
        self.assertEqual(r.status_code,201)
        detail=self.detail(r)
        self.client.force_login(self.other)
        with patch("apps.ai_core.file_intake.extract") as parse:
            self.assertEqual(self.upload().status_code,404)
            self.assertEqual(self.client.get(self.url).status_code,404)
            self.assertEqual(self.client.get(detail).status_code,404)
            self.assertEqual(self.client.delete(detail).status_code,404)
            self.assertEqual(self.client.get(self.detail(r,self.other_conv)).status_code,404)
            parse.assert_not_called()
        self.assertEqual(AIConversationAttachment.objects.count(),1)

    def test_disabled_hosted_and_anonymous(self):
        self.assertEqual(Client().get(self.url).status_code,401)
        with override_settings(VORNEQ_AI_FILE_INTAKE_ENABLED=False):
            self.assertEqual(self.upload().status_code,404)
        for env in ("staging","production"):
            with override_settings(VORNEQ_ENV=env):
                self.assertEqual(self.upload().status_code,404)
        with patch.dict(os.environ,{"RENDER":"true"}):
            self.assertEqual(self.upload().status_code,404)
        with override_settings(VORNEQ_AI_CONVERSATIONS_ACTOR_POLICY="allowlist",
                               VORNEQ_AI_CONVERSATIONS_ALLOWED_USER_IDS=""):
            self.assertEqual(self.upload().status_code,403)
        self.assertFalse(AIConversationAttachment.objects.exists())

    def test_csrf_and_invalid_upload(self):
        c=Client(enforce_csrf_checks=True)
        c.force_login(self.owner)
        self.assertEqual(self.upload(client=c).status_code,403)
        self.assertEqual(self.upload(name="x.pdf").status_code,400)
        self.assertEqual(self.upload(raw=b"bad").status_code,400)
        self.assertEqual(self.upload(raw=b"x"*(worker.MAX_INPUT+1)).status_code,413)
        self.assertFalse(AIConversationAttachment.objects.exists())

    def test_archived_trash_restore_and_cascade(self):
        r=self.upload()
        self.assertEqual(r.status_code,201)
        detail=self.detail(r)
        service.set_archived(self.owner,self.conv.pk,True)
        self.assertEqual(self.upload().status_code,400)
        service.move_to_trash(self.owner,self.conv.pk)
        self.assertEqual(self.client.get(detail).status_code,404)
        self.assertEqual(self.upload().status_code,404)
        service.restore(self.owner,self.conv.pk)
        self.assertEqual(self.client.get(detail).status_code,200)
        service.move_to_trash(self.owner,self.conv.pk)
        service.delete_permanently(self.owner,self.conv.pk)
        self.assertFalse(AIConversationAttachment.objects.exists())

    def test_quota_before_extraction(self):
        with patch("apps.ai_core.file_intake.MAX_PER_CONVERSATION",1):
            self.assertEqual(self.upload().status_code,201)
            with patch("apps.ai_core.file_intake.extract") as parse:
                self.assertEqual(self.upload().status_code,409)
                parse.assert_not_called()

    def test_rendered_panel_localization(self):
        for lang in ("fa","de","en"):
            page=self.client.get(reverse("ai_core:chat"),{"lang":lang})
            self.assertContains(page,"data-vq-attachments")
            self.assertContains(page,intake.LABELS[lang]["title"])
        with override_settings(VORNEQ_AI_FILE_INTAKE_ENABLED=False):
            self.assertNotContains(self.client.get(reverse("ai_core:chat")),"data-vq-attachments")
