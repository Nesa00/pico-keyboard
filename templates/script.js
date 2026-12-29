const toastEl = document.getElementById("toast");
let toastTimer;
function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2000);
}

const statusPill = document.getElementById("status-pill");
// Shift stays enabled: disabling it mid-hold could lose the release and leave Shift stuck
const hidButtons = document.querySelectorAll(".btn-run, #live-search, #tab-tv button, #tab-kbd button:not(#btn-shift)");

function setStatus(state) {
    const isBusy = state === "busy";
    statusPill.textContent = state;
    statusPill.classList.toggle("busy", isBusy);
    hidButtons.forEach(btn => { btn.disabled = isBusy; });
    if (!isBusy) syncLive();
}

// Derive per-session AES-128 key from SKEY + pinHash in sessionStorage
const SKEY = document.getElementById("app-root").dataset.sk || "";
const PIN_HASH = sessionStorage.getItem("pcd_k") || "";
const AES_KEY = (SKEY && PIN_HASH) ? hexToBytes(sha256(SKEY + PIN_HASH).slice(0, 32)) : null;

// Gives up after 10 s, so a request that hangs cannot block the page
function fetchTimeout(url, options = {}) {
    const ctl = new AbortController();
    setTimeout(() => ctl.abort(), 10000);
    return fetch(url, { ...options, signal: ctl.signal });
}

function postForm(url, data) {
    if (!AES_KEY) {
        showToast("Session key missing — please log in again");
        return Promise.resolve("Locked");
    }
    const plain = Object.keys(data)
        .map(k => encodeURIComponent(k) + "=" + encodeURIComponent(data[k]))
        .join("&");
    const iv = randomBytes(16);
    const ct = aes128Ctr(AES_KEY, iv, new TextEncoder().encode(plain));
    const body = "enc=" + bytesToHex(iv) + ":" + bytesToHex(ct);
    return fetchTimeout(url, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body
    }).then(r => r.text());
}

// Tabs
document.querySelectorAll(".tab-btn").forEach(btn => {
    btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
        document.querySelectorAll(".tab-panel").forEach(p => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById("tab-" + btn.dataset.tab).classList.add("active");
    });
});

// TV Remote Live Input
function sendLive(field, val) {
    // OK works like Enter in the text box: sent after the text, then the box is cleared
    if (val === "ENTER" && (liveInFlight || liveSearch.value)) {
        enterLive();
        return;
    }
    // Arrows, Back and Home can move to another field or screen
    if (field === "special" || val === "HOME") resetLive();
    postForm("/live", { [field]: val })
        .then(msg => {
            if (msg === "Busy") {
                setStatus("busy");
                showToast("Pico is busy, last input not sent");
            }
        })
        .catch(() => showToast("Request failed"));
}

const liveSearch = document.getElementById("live-search");
let liveSent = "";         // what the Pico has typed so far
let liveInFlight = false;
let liveEnter = false;     // Enter was pressed, send it once the text is in sync
let liveGen = 0;           // changes on reset, so replies to older requests are ignored
let liveJob = false;       // this box started the job the Pico is busy with
let liveStopLate = false;  // Stop was pressed while a request was still on its way

// Also called before any other action, so unsent text never lands in another window
function resetLive() {
    liveSearch.value = "";
    liveSearch.readOnly = false;
    liveSent = "";
    liveEnter = false;
    liveJob = false;
    liveGen++;
}

function enterLive() {
    liveEnter = true;
    liveSearch.readOnly = true;  // until Enter is sent, so no new text slips in before it
    syncLive();
}

// Sends the difference between the box and liveSent, one request at a time.
// More at once would queue up in the browser and hold back Stop and Kill.
function syncLive() {
    if (liveInFlight || liveSearch.disabled) return;
    // The Pico skips other characters, so they must not count when deleting
    const cur = liveSearch.value.replace(/[^\x20-\x7e]/g, "");
    let data, next;
    if (cur !== liveSent) {
        let keep = 0;
        while (keep < cur.length && cur[keep] === liveSent[keep]) keep++;
        if (keep < liveSent.length) {
            data = { special: "BACKSPACE", count: liveSent.length - keep };
            next = liveSent.slice(0, keep);
        } else {
            data = { text: cur.slice(keep) };
            next = cur;
        }
    } else if (liveEnter) {
        data = { special: "ENTER" };
    } else {
        liveJob = false;
        return;
    }

    const gen = liveGen;
    liveInFlight = true;
    postForm("/live", data).then(msg => {
        const queued = msg === "Typing..." || msg === "Deleting...";
        const stopIt = liveStopLate && queued;
        liveInFlight = false;
        liveStopLate = false;
        if (stopIt) postForm("/stop", {}).catch(() => {});
        if (gen === liveGen) {
            if (msg === "Busy") {
                setStatus("busy");
                if (liveJob) {
                    liveJob = false;  // our own job is still ending: try once more when idle
                } else {
                    showToast("Pico is busy, text not sent");
                    resetLive();
                }
                return;
            }
            if (msg !== "OK" && !queued) {
                showToast(msg);
                resetLive();
                return;
            }
            if (next === undefined) resetLive();
            else liveSent = next;
            liveJob = queued;
            if (queued) {
                setStatus("busy");
            } else if (liveSearch.disabled && (liveEnter || liveSearch.value !== liveSent)) {
                // Another device's job started meanwhile: do not send the rest after it
                showToast("Pico is busy, text not sent");
                resetLive();
            }
        }
        syncLive();
    }).catch(() => {
        // The Pico may have queued the text even though the reply was lost
        if (liveStopLate) postForm("/stop", {}).catch(() => {});
        liveInFlight = false;
        liveStopLate = false;
        showToast("Request failed, text box cleared");
        resetLive();
    });
}

liveSearch.addEventListener("input", syncLive);
liveSearch.addEventListener("keydown", e => {
    if (e.key === "Enter") {
        e.preventDefault();
        enterLive();
    }
});

// Commands & Info Modal
document.querySelectorAll(".btn-run").forEach(btn => {
    btn.addEventListener("click", () => {
        if (btn.dataset.admin && !confirm(`Run "${btn.dataset.id}" as administrator? The Pico accepts the Windows admin prompt for you.`)) return;
        resetLive();
        setStatus("busy");
        postForm("/run", { id: btn.dataset.id })
            .then(showToast)
            .catch(() => {
                setStatus("idle");
                showToast("Request failed");
            });
    });
});

const infoModal = document.getElementById("info-modal");
const infoTitle = document.getElementById("info-title");
const infoCode = document.getElementById("info-code");

document.querySelectorAll(".btn-info").forEach(btn => {
    btn.addEventListener("click", () => {
        const cid = btn.dataset.id;
        infoTitle.textContent = cid;
        infoCode.textContent = "Loading...";
        infoModal.classList.add("open");
        fetch("/info?id=" + encodeURIComponent(cid))
            .then(r => r.text())
            .then(code => { infoCode.textContent = code; })
            .catch(err => { infoCode.textContent = "Failed to load: " + err.message; });
    });
});

document.getElementById("btn-info-close").addEventListener("click", () => infoModal.classList.remove("open"));
infoModal.addEventListener("click", e => {
    if (e.target === infoModal) infoModal.classList.remove("open");
});

// Keyboard Tab
document.getElementById("btn-type-send").addEventListener("click", () => {
    const box = document.getElementById("type-box");
    const enter = document.getElementById("type-enter").checked ? "1" : "0";
    if (!box.value) return;
    resetLive();
    setStatus("busy");
    postForm("/type", { text: box.value, enter })
        .then(msg => {
            showToast(msg);
            box.value = "";
        })
        .catch(() => {
            setStatus("idle");
            showToast("Request failed");
        });
});

function sendTypeKey(k) {
    resetLive();
    postForm("/type", { special: k }).then(showToast);
}

const shiftBtn = document.getElementById("btn-shift");
const shiftDown = () => {
    shiftBtn.classList.add("btn-primary");
    postForm("/key", { action: "down", key: "LSHIFT" });
};
const shiftUp = () => {
    shiftBtn.classList.remove("btn-primary");
    postForm("/key", { action: "up", key: "LSHIFT" })
        .catch(() => showToast("Shift may be stuck, press Stop"));
};
shiftBtn.addEventListener("mousedown", () => {
    shiftDown();
    // On window, so Shift is released even if the mouse left the button
    window.addEventListener("mouseup", shiftUp, { once: true });
});
shiftBtn.addEventListener("touchstart", e => { e.preventDefault(); shiftDown(); });
shiftBtn.addEventListener("touchend", e => { e.preventDefault(); shiftUp(); });
shiftBtn.addEventListener("touchcancel", shiftUp);

// History & Reboot
document.getElementById("btn-hist-refresh").addEventListener("click", () => {
    fetch("/history").then(r => r.text()).then(t => {
        document.getElementById("history-box").textContent = t;
        showToast("History updated");
    });
});

document.getElementById("btn-hist-clear").addEventListener("click", () => {
    postForm("/history/clear", {}).then(() => {
        document.getElementById("history-box").textContent = "No history yet.";
        showToast("History cleared");
    });
});

document.getElementById("btn-reboot").addEventListener("click", () => {
    if (confirm("Reboot Pico W?")) {
        postForm("/reboot", {}).then(showToast);
    }
});

document.getElementById("btn-safemode").addEventListener("click", () => {
    if (confirm("Reboot Pico W into Safe Mode? (Web server will stay off until you reset again)")) {
        postForm("/reboot", { mode: "safe" }).then(showToast);
    }
});

const usbToggle = document.getElementById("usb-toggle");
usbToggle.checked = document.getElementById("usb-state").textContent.trim() === "on";
usbToggle.addEventListener("change", () => {
    const state = usbToggle.checked ? "on" : "off";
    const msg = state === "on"
        ? "Enable the USB drive? The drive and .env become visible to the connected PC, and the Pico reboots."
        : "Disable the USB drive? The drive is hidden from the PC, and the Pico reboots.";
    if (!confirm(msg)) { usbToggle.checked = !usbToggle.checked; return; }
    postForm("/usb", { state }).then(showToast).catch(() => { showToast("Request failed"); usbToggle.checked = !usbToggle.checked; });
});

// Stop ends the current job only; the status poll sets the page back to idle
document.getElementById("btn-stop").addEventListener("click", () => {
    // At once and always: text or Enter still waiting here must not be sent after Stop
    liveStopLate = liveInFlight;
    resetLive();
    postForm("/stop", {})
        .then(showToast)
        .catch(() => showToast("Request failed"));
});

document.getElementById("btn-kill").addEventListener("click", () => {
    resetLive();
    setStatus("busy");
    showToast("Killing & rebooting...");
    postForm("/reboot", {}).catch(() => {});
});


// Share Modal (QRious: Wi-Fi, Hostname, IP)
const shareModal = document.getElementById("share-modal");
const qrBox = document.getElementById("qr-box");
const qrLabel = document.getElementById("qr-label");
const qrTabs = {
    wifi: {
        btn: document.getElementById("qr-tab-wifi"),
        value: shareModal.dataset.wifi,
        label: "Wi-Fi: " + shareModal.dataset.ssid
    },
    host: {
        btn: document.getElementById("qr-tab-host"),
        value: shareModal.dataset.url,
        label: shareModal.dataset.url
    },
    ip: {
        btn: document.getElementById("qr-tab-ip"),
        value: shareModal.dataset.ip,
        label: shareModal.dataset.ip
    }
};

function renderQR(mode) {
    qrBox.innerHTML = "";
    Object.keys(qrTabs).forEach(k => {
        qrTabs[k].btn.className = (k === mode) ? "btn-primary btn-sm" : "btn-out btn-sm";
    });
    qrLabel.textContent = qrTabs[mode].label;
    if (typeof QRious !== "undefined") {
        const qr = new QRious({ value: qrTabs[mode].value, size: 180 });
        qrBox.appendChild(qr.canvas);
    }
}

function copyQrLabel() {
    const text = qrLabel.textContent.trim();
    if (!text) return;

    if (navigator.clipboard && window.isSecureContext) {
        navigator.clipboard.writeText(text).then(() => showToast("Copied!"));
        return;
    }

    // Fallback for plain HTTP (Pico W AP)
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try {
        document.execCommand("copy");
        showToast("Copied!");
    } catch {
        showToast("Copy failed");
    }
    document.body.removeChild(ta);
}

document.getElementById("btn-share").addEventListener("click", () => {
    shareModal.classList.add("open");
    renderQR("wifi");
});
Object.keys(qrTabs).forEach(k => {
    qrTabs[k].btn.addEventListener("click", () => renderQR(k));
});
qrLabel.addEventListener("click", copyQrLabel);
document.getElementById("btn-share-copy").addEventListener("click", copyQrLabel);
document.getElementById("btn-share-close").addEventListener("click", () => shareModal.classList.remove("open"));
shareModal.addEventListener("click", e => {
    if (e.target === shareModal) shareModal.classList.remove("open");
});

// Theme (Light/Dark + Accent Color)
const rootEl = document.documentElement;
const btnDark = document.getElementById("theme-dark");
const btnLight = document.getElementById("theme-light");
const swatches = document.querySelectorAll(".swatch");

function applyTheme(mode) {
    rootEl.dataset.theme = mode;
    localStorage.setItem("pcd_theme", mode);
    btnDark.className = (mode === "dark") ? "btn-primary btn-sm" : "btn-out btn-sm";
    btnLight.className = (mode === "light") ? "btn-primary btn-sm" : "btn-out btn-sm";
}

function applyAccent(color, hover) {
    rootEl.style.setProperty("--accent", color);
    rootEl.style.setProperty("--accent-hover", hover);
    localStorage.setItem("pcd_accent", color);
    localStorage.setItem("pcd_accent_hover", hover);
    swatches.forEach(s => s.classList.toggle("active", s.dataset.color === color));
}

btnDark.addEventListener("click", () => applyTheme("dark"));
btnLight.addEventListener("click", () => applyTheme("light"));
swatches.forEach(s => {
    s.addEventListener("click", () => applyAccent(s.dataset.color, s.dataset.hover));
});

applyTheme(localStorage.getItem("pcd_theme") || "dark");
applyAccent(
    localStorage.getItem("pcd_accent") || "#3b82f6",
    localStorage.getItem("pcd_accent_hover") || "#2563eb"
);

// Status Poll
let statusPending = false;
setInterval(() => {
    if (statusPending) return;
    statusPending = true;
    fetchTimeout("/status").then(r => {
        // Session is gone (e.g. after a reboot): reload to show the login page
        if (r.status === 401) location.reload();
        return r.ok ? r.text() : "";
    }).then(s => {
        const clean = s.trim().toLowerCase();
        if (clean) setStatus(clean);
    }).catch(() => {}).finally(() => { statusPending = false; });
}, 2500);