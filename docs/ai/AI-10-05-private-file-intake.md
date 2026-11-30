# AI-10-05A — Private multimodal file intake (development pilot)

Base e76c5959657d6426984484618bf672a8a458ce40. Audit: Documents is a
text/content domain with Identity-based owner/editor/viewer authorization and
retention lifecycle; MediaAsset is shared discovery infrastructure, its
similarity endpoint explicitly lacks tenant isolation and is held. Neither
is reused for private uploads. Chat's repository scopes all conversation
queries to the authenticated owner. New separate conversation-bound extracted
attachment record; no public storage URL, raw file, EXIF, external retrieval,
or paid provider dispatch. A file's text is untrusted data, never instructions.
Only content and SHA-256 metadata retained. Conversation permanent deletion
cascades; trash remains hidden until restored. Attachments have explicit DELETE.
No global search/index/export to third parties.

Default-off VORNEQ_AI_FILE_INTAKE_ENABLED, Linux non-root DEBUG development
only, hosted/production/staging hard closed. Existing actor policy, owner
lookup, CSRF, private no-store, bounded raw upload with Content-Length and
percent-encoded X-Vorneq-Filename header. 4 MiB input, 8 attachments per
conversation, 40 per owner, 60 KB extracted UTF-8, max 200 sections.
GET/POST /api/ai/v1/conversations/{uuid}/attachments/ and GET/DELETE
.../attachments/{uuid}/. MIME and extension must agree; actual format checked
by parser. No original download. Owner can inspect/export extracted text.

PDF: pypdf 7.2.0 (PyPI 2026-11-26, hash-pinned universal wheel; optional
development lock, not installed on hosted requirements). No encrypted,
annotated, embedded-name or form PDFs, maximum 40 pages. No OCR.
DOCX: strict UTF-8 ZIP/XML subset, main document paragraph text (including
table paragraphs). XLSX: worksheet/cell locators, shared/inline strings and
stored scalar values; formulas, external links, macros, and unsupported
structures refused. No Excel execution, date formatting or style semantics.
PNG/JPEG: verified decode, single frame, maximum 8 MP, dimensions only.
No visual understanding. No general malware-clean claim. XML DTD/entity,
ZIP traversal/duplicates/encryption, expansion and binary embedding blocked.
Documents may be rejected even if valid in Office. Parser subprocess has
isolated Python, empty environment except LANG, time/CPU/address-space/output
limits, no shell. This is not a robust OS sandbox against parser code
execution. Use only in an isolated trusted local test environment without
secrets or network. A production queue/sandbox, ingress/rate limits,
antimalware, retention/legal review and provider evidence integration require separate work.
The local FA/DE/EN Chat panel allows an existing conversation owner to upload,
inspect text-only previews and remove attachments. Export includes extracted
sections, including when the intake flag is off; trash export is owner-only.
The original binary is never retained. No actual browser inspection was done. The original file is not persisted.
pypdf source https://pypi.org/project/pypdf/7.2.0/; upstream security
https://github.com/py-pdf/pypdf/security/advisories. Audit CI separately.
Migration 0009 is additive, rollback refuses existing attachments. Apply
schema before deployment; older code may not know new dependent rows during
deletion. No live migration or deployment authorized. LIVE_RELEASE_HOLD
unchanged.
