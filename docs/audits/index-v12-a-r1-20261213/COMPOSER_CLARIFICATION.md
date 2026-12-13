# Composer clarification — design only

Baseline: `39dcbf4e3b0b514b97476b69b72017331614732d` | 2026-12-13 | DESIGN ONLY

Current `_hero.html`: GET named `search_page`, `q`, maxlength 200, required, search icon, explicit Search label, current placeholder “Search documents, products, sources or a topic…”. Separate `Open AI chat` link already exists only when `phase_c_chat_enabled`; else history link when `chat_history_available`, else disabled informational span. Existing privacy note says search retrieves records and does not generate an AI answer. No new endpoint is necessary.

Proposed copy for FA/DE/EN (translation review required):

| Element | EN | DE | FA |
|---|---|---|---|
| Label | Search VORNEQ | VORNEQ durchsuchen | جستجو در VORNEQ |
| Placeholder | Search documents, products, sources or a topic… | Dokumente, Produkte, Quellen oder Themen suchen… | جستجوی اسناد، محصولات، منابع یا موضوعات… |
| Hint | Search retrieves existing records; it does not generate AI answers. Do not enter confidential data. | Die Suche findet vorhandene Einträge und erzeugt keine KI-Antworten. Keine vertraulichen Daten eingeben. | جستجو اطلاعات موجود را پیدا می‌کند و پاسخ هوش مصنوعی تولید نمی‌کند. داده محرمانه وارد نکنید. |
| Chat (offered only) | Open AI chat | KI-Chat öffnen | باز کردن گفتگوی هوش مصنوعی |

History-only retains exact server-provided label and destination; unavailable retains noninteractive explanation. Login CTA distinct from capability entry. Keep route names, validated language parameter, privacy warning, no-JS form, Ctrl/Meta+Enter, IME handling, counter, clear, suggestions, max length and ARIA. No auto-submit, no input handoff to AI, no hardcoded /chat/. GET privacy risk: assess log/referrer/retention separately, without changing method in this stage.

Source: [hero](https://github.com/13640226/VORNEQ/blob/39dcbf4e3b0b514b97476b69b72017331614732d/templates/home/v10/_hero.html).
