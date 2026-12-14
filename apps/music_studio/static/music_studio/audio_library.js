(() => {
    "use strict";
    const root = document.querySelector("[data-audio-library]");
    if (!root) return;
    const form = root.querySelector("[data-audio-form]");
    const input = form.querySelector('input[type="file"]');
    const submit = form.querySelector('button[type="submit"]');
    const csrf = form.querySelector('[name="csrfmiddlewaretoken"]').value;
    const status = root.querySelector("[data-audio-status]");
    const player = root.querySelector("[data-audio-player]");
    const playing = root.querySelector("[data-audio-playing]");
    const limit = Number(root.dataset.maxBytes);
    let busy = false;
    function setBusy(value) {
        busy = value;
        submit.disabled = value;
        input.disabled = value;
        root.querySelectorAll("[data-audio-delete]").forEach(b => b.disabled = value);
    }
    function endpoint(value) {
        const url = new URL(value, location.href);
        if (url.origin !== location.origin) throw Error("invalid origin");
        return url.href;
    }
    function stop() {
        player.pause();
        player.removeAttribute("src");
        player.load();
        player.hidden = true;
        playing.textContent = "";
    }
    async function post(url, body, expected) {
        const response = await fetch(endpoint(url), {
            method: "POST", credentials: "same-origin", redirect: "error", cache: "no-store",
            headers: {"X-CSRFToken": csrf, "Content-Type": "application/octet-stream"},
            body
        });
        if (response.status !== expected) throw Error("request rejected");
    }
    form.addEventListener("submit", async e => {
        e.preventDefault();
        if (busy) return;
        const file = input.files[0];
        if (!file || !Number.isSafeInteger(limit) || file.size < 45 || file.size > limit) {
            status.textContent = root.dataset.sizeError; return;
        }
        setBusy(true);
        status.textContent = root.dataset.uploading;
        try { await post(root.dataset.uploadUrl, file, 201); location.reload(); }
        catch (_) { status.textContent = root.dataset.error; setBusy(false); }
    });
    root.querySelectorAll("[data-audio-play]").forEach(button => {
        button.disabled = false;
        button.addEventListener("click", async () => {
            try {
                stop();
                player.src = endpoint(button.dataset.audioPlay);
                player.hidden = false;
                playing.textContent = button.dataset.title;
                await player.play();
            } catch (_) { status.textContent = root.dataset.playError; }
        });
    });
    root.querySelectorAll("[data-audio-delete]").forEach(button => {
        button.addEventListener("click", async () => {
            if (busy || !window.confirm(root.dataset.deleteConfirm)) return;
            stop(); setBusy(true);
            try { await post(button.dataset.audioDelete, null, 200); location.reload(); }
            catch (_) { status.textContent = root.dataset.error; setBusy(false); }
        });
    });
    player.addEventListener("error", () => { if (player.hasAttribute("src")) status.textContent = root.dataset.playError; });
    setBusy(false);
})();
