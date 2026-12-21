import time
import microcontroller

# ==========================================
# EARLY NVM LOCK CHECK (Before Wi-Fi/Server)
# ==========================================
NVM_LOCK_OFFSET = 1040
NVM_LOCK_MAGIC = b"LK"
MAX_ATTEMPTS = 3


def read_failed_attempts():
    if bytes(microcontroller.nvm[NVM_LOCK_OFFSET : NVM_LOCK_OFFSET + 2]) != NVM_LOCK_MAGIC:
        return 0
    return microcontroller.nvm[NVM_LOCK_OFFSET + 2]


def write_failed_attempts(count):
    microcontroller.nvm[NVM_LOCK_OFFSET : NVM_LOCK_OFFSET + 3] = NVM_LOCK_MAGIC + bytes([min(count, 255)])


if read_failed_attempts() >= MAX_ATTEMPTS:
    msg = "SYSTEM LOCKED IN NVM (clear via terminal to unlock)"
    print(msg)
    time.sleep(2)
    try:
        from macros import type_text
        type_text(msg, press_enter=True)
    except Exception as e:
        print("HID error:", e)
    while True:
        time.sleep(1)

# ==========================================
# IMPORTS
# ==========================================
import gc
import os
import aesio
import hashlib
import ipaddress
import wifi
import socketpool
from adafruit_httpserver import (
    Server,
    Request,
    Response,
    FileResponse,
    ChunkedResponse,
    GET,
    POST,
)
from macros import (
    cmd_list,
    execute_command,
    set_poll_callback,
    type_text,
    send_special_key,
    send_media_key,
    press_key,
    release_key,
    release_all_keys,
    SPECIAL_KEYS,
    MEDIA_KEYS,
)

# ==========================================
# LOAD .env & SETTINGS
# ==========================================
def load_env(path="/.env"):
    env = {}
    try:
        with open(path, "r") as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                env[k.strip()] = v.strip().strip('"').strip("'")
    except OSError:
        print("Warning: .env not found")
    return env


ENV = load_env()
AP_HOSTNAME = ENV.get("AP_HOSTNAME", "pico")
AP_SSID = ENV.get("AP_SSID", f"{AP_HOSTNAME}-remote")
AP_PASSWORD = ENV.get("AP_PASSWORD", "12345678")
AP_TLD = ENV.get("AP_TLD", "lan").lstrip(".")
HOSTNAME = f"{AP_HOSTNAME}.{AP_TLD}" if AP_TLD else AP_HOSTNAME
AP_IP = ENV.get("AP_IP", "192.168.0.1")
AP_MASK = ENV.get("AP_MASK", "255.255.255.0")
PIN_SALT = ENV.get("PIN_SALT", "")
PIN_HASH = ENV.get("PIN_HASH", "")

NVM_HIST_OFFSET = 0
NVM_HIST_MAGIC = b"HS"
NVM_HIST_MAX = 1024

attempts = read_failed_attempts()
locked = False
active_sessions = {}
pending_nonces = []
running = False
pending_action = None
reboot_pending = None

# ==========================================
# NVM HISTORY
# ==========================================
def read_history():
    if bytes(microcontroller.nvm[NVM_HIST_OFFSET : NVM_HIST_OFFSET + 2]) != NVM_HIST_MAGIC:
        return "No history yet."
    length = (microcontroller.nvm[NVM_HIST_OFFSET + 2] << 8) | microcontroller.nvm[NVM_HIST_OFFSET + 3]
    if length == 0 or length > NVM_HIST_MAX:
        return "No history yet."
    raw = bytes(microcontroller.nvm[NVM_HIST_OFFSET + 4 : NVM_HIST_OFFSET + 4 + length])
    return raw.decode("utf-8", "ignore")


def append_history(entry):
    current = read_history()
    lines = [] if current == "No history yet." else current.splitlines()
    lines.insert(0, entry)
    data = "\n".join(lines).encode("utf-8")[:NVM_HIST_MAX]
    length = len(data)
    header = NVM_HIST_MAGIC + bytes([(length >> 8) & 0xFF, length & 0xFF])
    microcontroller.nvm[NVM_HIST_OFFSET : NVM_HIST_OFFSET + 4 + length] = header + data


def clear_history():
    microcontroller.nvm[NVM_HIST_OFFSET : NVM_HIST_OFFSET + 4] = b"\x00\x00\x00\x00"


# ==========================================
# HELPERS, AUTH & AES-128-CTR
# ==========================================
def escape_html(text):
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def escape_wifi(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace(":", "\\:")


def url_decode(s):
    if not s:
        return ""
    s = s.replace("+", " ")
    out = bytearray()
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "%" and i + 2 < n:
            try:
                out.append(int(s[i + 1 : i + 3], 16))
                i += 3
                continue
            except ValueError:
                pass
        out.extend(s[i].encode("utf-8"))
        i += 1
    return out.decode("utf-8", "ignore")


def hex_to_bytes(h):
    return bytes(int(h[i : i + 2], 16) for i in range(0, len(h), 2))


def find_cmd(cid):
    for cmds in cmd_list.values():
        if cid in cmds:
            return cmds[cid]
    return None


def extract_func(path, fn_name):
    lines = []
    capturing = False
    try:
        with open(path, "r") as f:
            for line in f:
                if not capturing:
                    if line.startswith(f"def {fn_name}("):
                        capturing = True
                        lines.append(line)
                else:
                    if line.strip() and not line.startswith((" ", "\t")):
                        break
                    lines.append(line)
    except OSError:
        pass
    return "".join(lines).rstrip()


def parse_qs(qs):
    out = {}
    if not qs:
        return out
    for pair in qs.split("&"):
        if "=" in pair:
            k, v = pair.split("=", 1)
            out[url_decode(k)] = url_decode(v)
    return out


def constant_time_compare(a, b):
    if len(a) != len(b):
        return False
    res = 0
    for x, y in zip(a, b):
        res |= ord(x) ^ ord(y)
    return res == 0


def issue_nonce():
    nonce = "".join("{:02x}".format(b) for b in os.urandom(16))
    pending_nonces.append(nonce)
    if len(pending_nonces) > 10:
        pending_nonces.pop(0)
    return nonce


def check_pin_nonce(nonce, client_response):
    if not nonce or not client_response or not PIN_HASH or nonce not in pending_nonces:
        return False
    pending_nonces.remove(nonce)
    h = hashlib.new("sha256")
    h.update((nonce + PIN_HASH.lower()).encode("utf-8"))
    expected = "".join("{:02x}".format(b) for b in h.digest())
    return constant_time_compare(client_response.lower(), expected)


def get_session(request: Request):
    for part in request.headers.get("Cookie", "").split(";"):
        part = part.strip()
        if part.startswith("sid="):
            return active_sessions.get(part[4:])
    return None


def deny(request: Request):
    return reply(request, "Access denied", 401, "Unauthorized", "text/plain")


def get_form(request: Request):
    sess = get_session(request)
    enc = (request.form_data or {}).get("enc", "")
    if not sess or ":" not in enc:
        return None
    try:
        iv_hex, ct_hex = enc.split(":", 1)
        iv = hex_to_bytes(iv_hex)
        ct = hex_to_bytes(ct_hex)
        if len(iv) != 16:
            return None
        out = bytearray(len(ct))
        aesio.AES(sess["aes_key"], aesio.MODE_CTR, iv).decrypt_into(ct, out)
        return parse_qs(out.decode("utf-8", "ignore"))
    except Exception as e:
        print("Decrypt error:", repr(e))
        return None


def render_commands_html():
    panels = []
    for category, cmds in cmd_list.items():
        items = []
        for cid, info in cmds.items():
            cid_e = escape_html(cid)
            desc_e = escape_html(info.get("desc", cid))
            items.append(
                f'<div class="cmd-item">'
                f'<div class="cmd-info"><strong>{cid_e}</strong><span>{desc_e}</span></div>'
                f'<div class="cmd-btns">'
                f'<button type="button" class="btn-out btn-info" data-id="{cid_e}">Info</button>'
                f'<button type="button" class="btn-run" data-id="{cid_e}">Run</button>'
                f'</div></div>'
            )
        panels.append(
            f'<details class="panel" open>'
            f'<summary class="panel-title">{escape_html(category)}</summary>'
            f'{"".join(items)}'
            f'</details>'
        )
    return "".join(panels)


def lock_system():
    global locked
    locked = True
    active_sessions.clear()
    pending_nonces.clear()
    print("SYSTEM LOCKED IN NVM (clear via terminal to unlock)")


def load_file(filename):
    with open(f"/templates/{filename}", "r") as f:
        return f.read()


def render_login(error_html=""):
    return (
        load_file("login.html")
        .replace("{{NAME}}", escape_html(AP_HOSTNAME))
        .replace("{{ERROR}}", error_html)
        .replace("{{NONCE}}", issue_nonce())
        .replace("{{SALT}}", PIN_SALT)
    )


def render_locked():
    return load_file("locked.html").replace("{{NAME}}", escape_html(AP_HOSTNAME))


def reply(request, body, status_code=200, status_text="OK", content_type="text/html"):
    return Response(
        request,
        body,
        status=(status_code, status_text),
        content_type=content_type,
        headers={"Connection": "close"},
    )


def redirect(request, location, headers=None):
    hdrs = {"Location": location, "Connection": "close"}
    if headers:
        hdrs.update(headers)
    return Response(request, "", status=(303, "See Other"), headers=hdrs)


def make_control_streamer(skey):
    def stream_control_page():
        gc.collect()
        name_e = escape_html(AP_HOSTNAME)
        url = f"http://{HOSTNAME}"
        ip = str(wifi.radio.ipv4_address_ap)
        wifi_qr = escape_html(f"WIFI:T:WPA;S:{escape_wifi(AP_SSID)};P:{escape_wifi(AP_PASSWORD)};;")
        ssid_e = escape_html(AP_SSID)
        with open("/templates/control.html", "r") as f:
            for line in f:
                if "{{" in line:
                    if "{{NAME}}" in line:
                        line = line.replace("{{NAME}}", name_e)
                    if "{{SKEY}}" in line:
                        line = line.replace("{{SKEY}}", skey)
                    if "{{COMMANDS}}" in line:
                        line = line.replace("{{COMMANDS}}", render_commands_html())
                    if "{{HISTORY}}" in line:
                        line = line.replace("{{HISTORY}}", escape_html(read_history()))
                    if "{{URL}}" in line:
                        line = line.replace("{{URL}}", url)
                    if "{{IP}}" in line:
                        line = line.replace("{{IP}}", ip)
                    if "{{WIFI_QR}}" in line:
                        line = line.replace("{{WIFI_QR}}", wifi_qr)
                    if "{{SSID}}" in line:
                        line = line.replace("{{SSID}}", ssid_e)
                yield line
    return stream_control_page


# ==========================================
# WIFI AP & LIGHTWEIGHT DNS
# ==========================================
wifi.radio.start_ap(ssid=AP_SSID, password=AP_PASSWORD)
wifi.radio.set_ipv4_address_ap(
    ipv4=ipaddress.IPv4Address(AP_IP),
    netmask=ipaddress.IPv4Address(AP_MASK),
    gateway=ipaddress.IPv4Address(AP_IP),
)
ap_ip = str(wifi.radio.ipv4_address_ap)
ap_ip_bytes = bytes(int(x) for x in ap_ip.split("."))
print(f"AP Started: {AP_SSID} | IP: http://{ap_ip} ({AP_MASK}) | Host: http://{HOSTNAME}")

pool = socketpool.SocketPool(wifi.radio)
server = Server(pool, debug=False)

dns_sock = pool.socket(pool.AF_INET, pool.SOCK_DGRAM)
dns_sock.setblocking(False)
try:
    dns_sock.bind(("0.0.0.0", 53))
except OSError as e:
    print("DNS bind skipped:", e)
    dns_sock = None

dns_buf = bytearray(512)


def poll_dns():
    if dns_sock is None:
        return
    try:
        size, addr = dns_sock.recvfrom_into(dns_buf)
        if size < 12:
            return
        pkt = bytes(dns_buf[:size])
        resp = (
            pkt[:2]
            + b"\x81\x80"
            + pkt[4:6]
            + pkt[4:6]
            + b"\x00\x00\x00\x00"
            + pkt[12:]
            + b"\xc0\x0c\x00\x01\x00\x01\x00\x00\x00\x3c\x00\x04"
            + ap_ip_bytes
        )
        dns_sock.sendto(resp, addr)
    except OSError:
        pass


# ==========================================
# ROUTES
# ==========================================
@server.route("/", GET)
def home(request: Request):
    if locked:
        return reply(request, render_locked(), 401, "Unauthorized")
    sess = get_session(request)
    if sess is not None:
        return ChunkedResponse(
            request,
            make_control_streamer(sess["skey"]),
            content_type="text/html",
            headers={"Connection": "close"},
        )
    return reply(request, render_login())


@server.route("/style.css", GET)
def serve_css(request: Request):
    return FileResponse(request, "style.css", root_path="/templates")


@server.route("/crypto.js", GET)
def serve_crypto(request: Request):
    return FileResponse(request, "crypto.js", root_path="/templates")


@server.route("/qr.js", GET)
def serve_qr(request: Request):
    return FileResponse(request, "qr.js", root_path="/templates")


@server.route("/script.js", GET)
def serve_js(request: Request):
    return FileResponse(request, "script.js", root_path="/templates")


@server.route("/login", POST)
def login(request: Request):
    global attempts
    if locked:
        return reply(request, render_locked(), 401, "Unauthorized")

    form = request.form_data or {}
    if check_pin_nonce(form.get("nonce", ""), form.get("response", "")):
        attempts = 0
        write_failed_attempts(0)
        token = "".join("{:02x}".format(b) for b in os.urandom(16))
        skey = "".join("{:02x}".format(b) for b in os.urandom(16))
        h = hashlib.new("sha256")
        h.update((skey + PIN_HASH.lower()).encode("utf-8"))
        active_sessions[token] = {"skey": skey, "aes_key": h.digest()[:16]}
        return redirect(request, "/", headers={"Set-Cookie": f"sid={token}; HttpOnly; SameSite=Strict; Path=/"})

    attempts += 1
    write_failed_attempts(attempts)
    if attempts >= MAX_ATTEMPTS:
        lock_system()
        return reply(request, render_locked(), 401, "Unauthorized")

    err_html = f'<div class="alert">Incorrect PIN. {MAX_ATTEMPTS - attempts} attempt(s) left.</div>'
    return reply(request, render_login(err_html), 401, "Unauthorized")


@server.route("/status", GET)
def status(request: Request):
    if locked or not get_session(request): return deny(request)
    return reply(request, "busy" if (running or pending_action) else "idle", 200, "OK", "text/plain")


@server.route("/history", GET)
def get_history(request: Request):
    if locked or not get_session(request): return deny(request)
    return reply(request, read_history(), 200, "OK", "text/plain")


@server.route("/history/clear", POST)
def post_clear_history(request: Request):
    if locked or not get_session(request): return deny(request)
    if get_form(request) is None: return reply(request, "Invalid payload", 400, "Bad Request", "text/plain")
    clear_history()
    return reply(request, "Cleared", 200, "OK", "text/plain")


@server.route("/info", GET)
def cmd_info(request: Request):
    if locked or not get_session(request): return deny(request)
    gc.collect()
    try:
        cid = url_decode(request.query_params.get("id", ""))
        info = find_cmd(cid)
        if not info:
            return reply(request, f"Unknown command: {cid}", 404, "Not Found", "text/plain")

        fn_name = getattr(info.get("cmd"), "__name__", "")
        body = extract_func("/macros.py", fn_name) if fn_name else ""

        if body and "run_in_cmd(" in body and fn_name != "run_in_cmd":
            helper = extract_func("/macros.py", "run_in_cmd")
            if helper:
                body = body + "\n\n# --- Helper ---\n" + helper

        if not body:
            body = str(info.get("desc", ""))
        return reply(request, body, 200, "OK", "text/plain")
    except Exception as e:
        return reply(request, f"Info error: {repr(e)}", 500, "Internal Server Error", "text/plain")


@server.route("/run", POST)
def run_cmd(request: Request):
    global pending_action
    if locked or not get_session(request): return deny(request)
    if running or pending_action is not None: return reply(request, "Busy", 409, "Conflict", "text/plain")
    form = get_form(request)
    if form is None: return reply(request, "Invalid payload", 400, "Bad Request", "text/plain")
    cid = form.get("id", "")
    if not find_cmd(cid): return reply(request, "Unknown command", 400, "Bad Request", "text/plain")
    pending_action = ("cmd", cid)
    return reply(request, f"Running {cid}...", 200, "OK", "text/plain")


@server.route("/type", POST)
def type_route(request: Request):
    global pending_action
    if locked or not get_session(request): return deny(request)
    if running or pending_action is not None: return reply(request, "Busy", 409, "Conflict", "text/plain")
    form = get_form(request)
    if form is None: return reply(request, "Invalid payload", 400, "Bad Request", "text/plain")
    special = form.get("special", "")
    if special:
        if special not in SPECIAL_KEYS: return reply(request, "Unknown key", 400, "Bad Request", "text/plain")
        pending_action = ("special", special)
        return reply(request, f"Sending {special}...", 200, "OK", "text/plain")
    text = form.get("text", "")
    if not text: return reply(request, "Empty", 400, "Bad Request", "text/plain")
    pending_action = ("text", text, form.get("enter", "0") == "1")
    return reply(request, "Typing...", 200, "OK", "text/plain")


@server.route("/key", POST)
def key_state(request: Request):
    if locked or not get_session(request): return deny(request)
    form = get_form(request)
    if form is None: return reply(request, "Invalid payload", 400, "Bad Request", "text/plain")
    action = form.get("action", "")
    key = form.get("key", "")
    if action == "down" and key in SPECIAL_KEYS:
        press_key(key)
    elif action == "up" and key in SPECIAL_KEYS:
        release_key(key)
    elif action == "release_all":
        release_all_keys()
    return reply(request, "OK", 200, "OK", "text/plain")


@server.route("/live", POST)
def live_input(request: Request):
    if locked or not get_session(request): return deny(request)
    if running or pending_action is not None: return reply(request, "Busy", 409, "Conflict", "text/plain")
    form = get_form(request)
    if form is None: return reply(request, "Invalid payload", 400, "Bad Request", "text/plain")

    media = form.get("media", "")
    if media:
        if media not in MEDIA_KEYS: return reply(request, "Unknown media key", 400, "Bad Request", "text/plain")
        send_media_key(media)
        return reply(request, "OK", 200, "OK", "text/plain")

    special = form.get("special", "")
    if special:
        if special not in SPECIAL_KEYS: return reply(request, "Unknown key", 400, "Bad Request", "text/plain")
        send_special_key(special)
        return reply(request, "OK", 200, "OK", "text/plain")

    text = form.get("text", "")
    if text:
        type_text(text[:20], False)
        return reply(request, "OK", 200, "OK", "text/plain")

    return reply(request, "Empty", 400, "Bad Request", "text/plain")


@server.route("/reboot", POST)
def reboot_device(request: Request):
    global reboot_pending
    if locked or not get_session(request): return deny(request)
    form = get_form(request)
    if form is None: return reply(request, "Invalid payload", 400, "Bad Request", "text/plain")
    mode = form.get("mode", "normal")
    reboot_pending = "safe" if mode == "safe" else "normal"
    msg = "Rebooting into Safe Mode..." if reboot_pending == "safe" else "Rebooting..."
    return reply(request, msg, 200, "OK", "text/plain")


# ==========================================
# MAIN LOOP
# ==========================================
def macro_poll():
    try:
        server.poll()
    except Exception:
        pass
    return reboot_pending is not None

set_poll_callback(macro_poll)

server.start(ap_ip, port=80)
gc.collect()
print("Free RAM at startup:", gc.mem_free(), "bytes")

while True:
    poll_dns()
    try:
        server.poll()
    except (BrokenPipeError, ConnectionResetError):
        pass
    except Exception as e:
        print("Server poll error:", repr(e))
        gc.collect()

    if reboot_pending:
        release_all_keys()
        time.sleep(0.2)
        if reboot_pending == "safe":
            microcontroller.on_next_reset(microcontroller.RunMode.SAFE_MODE)
        microcontroller.reset()

    if pending_action is not None:
        running = True
        act = pending_action
        pending_action = None
        try:
            if act[0] == "cmd":
                execute_command(act[1])
                append_history(f"CMD: {act[1]}")
            elif act[0] == "special":
                send_special_key(act[1])
                append_history(f"KEY: {act[1]}")
            elif act[0] == "text":
                type_text(act[1], act[2])
                append_history(f"TXT: {act[1][:24]}")
        except Exception as e:
            print("Action error:", repr(e))
        finally:
            running = False

    if gc.mem_free() < 45000:
        gc.collect()

    time.sleep(0.001)