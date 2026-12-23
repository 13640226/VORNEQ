/* MEMORY-02: manage one's own notes through /api/memory/v1/.
   Notes are untrusted text: they reach the page only through textContent and value. */
(() => {
  "use strict";
  const root = document.querySelector("[data-vq-memory]");
  if (!root) return;
  const text = JSON.parse(document.getElementById("vq-memory-labels").textContent);
  const find = (name) => root.querySelector(`[data-${name}]`);
  const ALWAYS = Number(root.dataset.always);
  const DEFAULT = Number(root.dataset.default);
  const PAGE = Number(root.dataset.pageSize);
  const NIL = "00000000-0000-0000-0000-000000000000";
  const items = find("items");
  const more = find("more");
  const status = find("status");
  const dialog = find("dialog");
  let view = "live";
  let loaded = 0;
  let allowed = false;
  let listRequest = 0;

  const el = (tag, className, content) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content !== undefined) node.textContent = content;
    return node;
  };

  function say(message, isError) {
    status.dataset.kind = isError ? "error" : "ok";
    status.textContent = message;
  }

  async function api(url, method = "GET", body) {
    const options = { method, credentials: "same-origin", headers: { Accept: "application/json" } };
    if (method !== "GET") {
      options.headers["X-CSRFToken"] = root.querySelector("[name=csrfmiddlewaretoken]").value;
      if (body !== undefined) {
        options.headers["Content-Type"] = "application/json";
        options.body = JSON.stringify(body);
      }
    }
    const reply = await fetch(url, options);
    let data = {};
    try { data = await reply.json(); } catch { /* handled as a general error below */ }
    if (!reply.ok) {
      // A 403 without an API code is the CSRF check: the sign-in changed in another tab.
      const code = data.error || (reply.status === 403 ? "authentication_required" : undefined);
      throw Object.assign(new Error("memory request failed"), { code });
    }
    return data;
  }

  const fail = (error) => say(text[`err_${error.code}`] || text.err_other, true);
  const noteUrl = (id) => root.dataset.detailUrl.replace(NIL, id);

  /* Runs one user action; its button stays disabled until the server has answered. */
  async function act(button, work, done) {
    if (button.disabled) return false;
    button.disabled = true;
    try {
      await work();
      if (done) say(done);
      return true;
    } catch (error) {
      fail(error);
      if (error.code === "not_found") await load(true);
      if (error.code === "consent_required") await loadConsent();
      return false;
    } finally {
      button.disabled = false;
    }
  }

  function confirmFirst(title, message, action) {
    find("dialog-title").textContent = title;
    find("dialog-text").textContent = message;
    find("dialog-confirm").textContent = action;
    dialog.returnValue = "cancel";
    dialog.showModal();
    return new Promise((resolve) => {
      dialog.addEventListener("close", () => resolve(dialog.returnValue === "confirm"), { once: true });
    });
  }

  function button(label, className, onClick) {
    const node = el("button", className || "vq-btn", label);
    node.type = "button";
    node.addEventListener("click", () => onClick(node));
    return node;
  }

  function showNote(row, note) {
    const parts = [];
    const body = el("p", "vq-mem__text", note.content);
    body.dir = "auto";
    parts.push(body);
    if (note.importance >= ALWAYS && view === "live") parts.push(el("span", "vq-mem__badge", text.always_badge));
    if (note.scope === "conversation") parts.push(el("span", "vq-mem__badge", text.chat_badge));
    const actions = el("div", "vq-mem__row");
    const reload = (work, done) => async (node) => {
      if (await act(node, work, done)) { await load(true); find("list-title").focus(); }
    };
    if (view === "live") {
      actions.append(
        button(text.edit, "", () => editNote(row, note)),
        button(text.remove, "", reload(() => api(noteUrl(note.id), "DELETE"), text.done_trashed)));
    } else {
      const destroy = reload(() => api(`${noteUrl(note.id)}?permanent=1`, "DELETE"), text.done_destroyed);
      actions.append(
        button(text.restore, "", reload(
          () => api(root.dataset.restoreUrl.replace(NIL, note.id), "POST", {}), text.done_restored)),
        button(text.destroy, "vq-btn vq-mem__danger", async (node) => {
          if (await confirmFirst(text.destroy_title, text.destroy_text, text.destroy)) await destroy(node);
        }));
    }
    parts.push(actions);
    row.replaceChildren(...parts);
  }

  function editNote(row, note) {
    const field = el("textarea");
    field.id = `vq-mem-${note.id}`;
    field.rows = 3;
    field.dir = "auto";
    field.maxLength = Math.max(Number(root.dataset.limit), note.content.length);
    field.value = note.content;
    field.readOnly = !allowed;                       // content changes need consent
    const label = el("label", "", text.edit_label);
    label.htmlFor = field.id;
    const check = el("label", "vq-mem__check");
    const box = el("input");
    box.type = "checkbox";
    box.checked = note.importance >= ALWAYS;
    check.append(box, el("span", "", root.querySelector("[data-add] .vq-mem__check span").textContent));
    const close = (current) => {
      showNote(row, current);
      row.querySelector("button").focus();
    };
    const actions = el("div", "vq-mem__row");
    actions.append(
      button(text.save, "vq-mem__primary", (node) => {
        const changes = {};
        if (field.value.trim() !== note.content) changes.content = field.value;
        if (box.checked !== (note.importance >= ALWAYS)) changes.importance = box.checked ? ALWAYS : DEFAULT;
        if (!Object.keys(changes).length) return close(note);
        return act(node, async () => close((await api(noteUrl(note.id), "PATCH", changes)).memory), text.done_updated);
      }),
      button(text.cancel, "", () => close(note)));
    row.replaceChildren(label, field, check, actions);
    field.focus();
  }

  async function load(reset) {
    const request = ++listRequest;
    const total = find("total");
    if (reset) loaded = 0;
    more.disabled = true;
    try {
      const url = `${root.dataset.listUrl}?limit=${PAGE}&offset=${loaded}${view === "trash" ? "&trash=1" : ""}`;
      const data = await api(url);
      if (request !== listRequest) return;           // a newer list was requested meanwhile
      if (reset) items.replaceChildren();
      for (const note of data.memories) {
        const row = el("li", "vq-mem__item");
        showNote(row, note);
        items.append(row);
      }
      loaded += data.memories.length;
      more.hidden = loaded >= data.total || !data.memories.length;
      total.textContent = data.total ? text.total.replace("{count}", data.total)
        : view === "trash" ? text.empty_trash : text.empty;
    } catch (error) {
      if (request === listRequest) { total.textContent = ""; fail(error); }
    } finally {
      if (request === listRequest) more.disabled = false;
    }
  }

  function showConsent(consent) {
    allowed = consent.state === "granted" && consent.policy_version === consent.current_policy_version;
    find("state").textContent = allowed ? text.state_on : text.state_off;
    find("consent-on").hidden = allowed;
    find("consent-off").hidden = !allowed;
    find("add").hidden = !allowed;
  }

  async function loadConsent() {
    try {
      showConsent((await api(root.dataset.consentUrl)).consent);
    } catch (error) {
      fail(error);
    }
  }

  const setConsent = (granted) => async () =>
    showConsent((await api(root.dataset.consentUrl, "POST", { granted })).consent);

  find("consent-on").addEventListener("click", async (event) => {
    if (await act(event.currentTarget, setConsent(true), text.done_on)) find("text").focus();
  });
  find("consent-off").addEventListener("click", async (event) => {
    const node = event.currentTarget;
    if (!await confirmFirst(text.off_title, text.off_text, text.off)) return;
    if (await act(node, setConsent(false), text.done_off)) find("consent-on").focus();
  });

  const field = find("text");
  const count = () => { find("count").textContent = field.value.length; };
  field.addEventListener("input", count);
  find("add-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const box = find("always-input");
    const saved = await act(event.currentTarget.querySelector("[type=submit]"), () => api(
      root.dataset.listUrl, "POST", { content: field.value, importance: box.checked ? ALWAYS : DEFAULT }), text.done_saved);
    if (!saved) return;
    field.value = "";
    box.checked = false;
    count();
    setView("live");
  });

  function setView(next) {
    view = next;
    for (const node of root.querySelectorAll("[data-view]")) {
      node.setAttribute("aria-pressed", String(node.dataset.view === view));
    }
    find("trash-hint").hidden = view !== "trash";
    items.replaceChildren();
    more.hidden = true;
    find("total").textContent = text.loading;
    load(true);
  }
  for (const node of root.querySelectorAll("[data-view]")) {
    node.addEventListener("click", () => setView(node.dataset.view));
  }
  more.addEventListener("click", () => load(false));

  find("delete-all").addEventListener("click", async (event) => {
    const node = event.currentTarget;
    if (!await confirmFirst(text.delete_all_title, text.delete_all_text, text.delete_all)) return;
    if (await act(node, () => api(root.dataset.deleteAllUrl, "POST", { confirm: true }), text.done_all)) load(true);
  });

  count();
  loadConsent();
  setView("live");
})();
