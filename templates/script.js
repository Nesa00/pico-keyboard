const toastEl = document.getElementById("toast");
let toastTimer;
function showToast(msg) {
    toastEl.textContent = msg;
    toastEl.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => toastEl.classList.remove("show"), 2000);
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
        postForm("/run", { id: btn.dataset.id }).then(showToast);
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
            .catch(() => { infoCode.textContent = "Failed to load."; });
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
    postForm("/type", { text: box.value, enter }).then(msg => {
        showToast(msg);
        box.value = "";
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

document.getElementById("btn-share").addEventListener("click", () => {
    shareModal.classList.add("open");
    renderQR("wifi");
});
qrTabs.wifi.btn.addEventListener("click", () => renderQR("wifi"));
qrTabs.host.btn.addEventListener("click", () => renderQR("host"));
qrTabs.ip.btn.addEventListener("click", () => renderQR("ip"));
document.getElementById("btn-share-close").addEventListener("click", () => shareModal.classList.remove("open"));
shareModal.addEventListener("click", e => {
    if (e.target === shareModal) shareModal.classList.remove("open");
});

// Status Poll
const statusPill = document.getElementById("status-pill");
setInterval(() => {
    fetch("/status").then(r => r.ok ? r.text() : "").then(s => {
        if (!s) return;
        statusPill.textContent = s;
        statusPill.classList.toggle("busy", s === "busy");
    }).catch(() => {});
}, 2500);