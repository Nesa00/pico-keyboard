const toastEl = document.getElementById("toast");
let toastTimer;
function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2000);
}

const statusPill = document.getElementById("status-pill");
const hidButtons = document.querySelectorAll(".btn-run, #tab-tv button, #tab-keys button");

function setStatus(state) {
    const isBusy = state === "busy";
    statusPill.textContent = state;
    statusPill.classList.toggle("busy", isBusy);
    hidButtons.forEach(btn => { btn.disabled = isBusy; });
}

// Derive per-session AES-128 key from SKEY + pinHash in sessionStorage
const SKEY = document.getElementById("app-root").dataset.sk || "";
const PIN_HASH = sessionStorage.getItem("pcd_k") || "";
const AES_KEY = (SKEY && PIN_HASH) ? hexToBytes(sha256(SKEY + PIN_HASH).slice(0, 32)) : null;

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
    return fetch(url, {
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
    postForm("/live", { [field]: val });
}

const liveSearch = document.getElementById("live-search");
let lastLiveVal = "";
liveSearch.addEventListener("input", () => {
    const cur = liveSearch.value;
    if (cur.length > lastLiveVal.length) {
        sendLive("text", cur.slice(lastLiveVal.length));
    } else if (cur.length < lastLiveVal.length) {
        const diff = lastLiveVal.length - cur.length;
        for (let i = 0; i < diff; i++) sendLive("special", "BACKSPACE");
    }
    lastLiveVal = cur;
});
liveSearch.addEventListener("keydown", e => {
    if (e.key === "Enter") {
        e.preventDefault();
        sendLive("special", "ENTER");
        liveSearch.value = "";
        lastLiveVal = "";
    }
});

// Commands & Info Modal
document.querySelectorAll(".btn-run").forEach(btn => {
    btn.addEventListener("click", () => {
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
    postForm("/type", { special: k }).then(showToast);
}

const shiftBtn = document.getElementById("btn-shift");
const shiftDown = () => {
    shiftBtn.classList.add("btn-primary");
    postForm("/key", { action: "down", key: "LSHIFT" });
};
const shiftUp = () => {
    shiftBtn.classList.remove("btn-primary");
    postForm("/key", { action: "up", key: "LSHIFT" });
};
shiftBtn.addEventListener("mousedown", shiftDown);
shiftBtn.addEventListener("mouseup", shiftUp);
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

document.getElementById("btn-kill").addEventListener("click", () => {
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
setInterval(() => {
    fetch("/status").then(r => r.ok ? r.text() : "").then(s => {
        const clean = s.trim().toLowerCase();
        if (clean) setStatus(clean);
    }).catch(() => {});
}, 2500);