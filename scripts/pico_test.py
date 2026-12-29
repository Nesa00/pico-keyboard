"""Pico Keyboard attack tests. Run ONLY from a PC joined to the Pico's Wi-Fi.

Two tests:
  flood    - sends many quick GET / requests and reports how fast the Pico
             answers and whether it slows down or stops. No lasting effect.
  lockout  - sends 3 wrong logins, confirms the Pico locks. LOCKS THE DEVICE:
             afterwards you must unlock it over USB (see docs/readme.md).

Install the one dependency while still online:
    py -m pip install requests

Then join the Pico's Wi-Fi and run (from the project root):
    py scripts/pico_test.py flood
    py scripts/pico_test.py flood 500
    py scripts/pico_test.py lockout        # will lock the Pico
"""
import hashlib
import re
import sys
import time

try:
    import requests
except ImportError:
    sys.exit("Install requests first (while online): py -m pip install requests")

BASE = "http://192.168.0.1"
TIMEOUT = 5


def get_nonce_and_salt():
    html = requests.get(BASE + "/", timeout=TIMEOUT).text
    nonce = re.search(r'id="nonce"[^>]*value="([0-9a-f]+)"', html)
    salt = re.search(r'const SALT = "([0-9a-f]*)"', html)
    if not nonce:
        sys.exit("No login page returned. Is the PC on the Pico's Wi-Fi, and is it already locked?")
    return nonce.group(1), (salt.group(1) if salt else "")


def flood(count):
    print(f"Sending {count} quick requests to {BASE}/ ...")
    times, fails = [], 0
    start = time.perf_counter()
    for i in range(count):
        t = time.perf_counter()
        try:
            requests.get(BASE + "/", timeout=TIMEOUT)
            times.append(time.perf_counter() - t)
        except Exception:
            fails += 1
        if (i + 1) % 50 == 0:
            ok = len(times)
            avg = (sum(times) / ok * 1000) if ok else 0
            print(f"  {i+1:>4}: {ok} ok, {fails} failed/timed out, avg {avg:.0f} ms")
    total = time.perf_counter() - start
    ok = len(times)
    print(f"\nDone in {total:.1f}s. {ok} answered, {fails} failed or timed out.")
    if times:
        print(f"Fastest {min(times)*1000:.0f} ms, slowest {max(times)*1000:.0f} ms, "
              f"average {sum(times)/ok*1000:.0f} ms.")
    print("Failures/timeouts or a rising average mean the Pico is overloaded (a denial of service).")
    print("The Pico recovers on its own once the flood stops.")


def lockout():
    print("This LOCKS the Pico. You will unlock it over USB afterwards.\n")
    for i in range(1, 4):
        nonce, salt = get_nonce_and_salt()
        # A real, fresh nonce with a deliberately wrong password, so it counts as a failed try
        wrong_hash = hashlib.sha256((salt + "definitely-wrong-password").encode()).hexdigest()
        response = hashlib.sha256((nonce + wrong_hash).encode()).hexdigest()
        r = requests.post(BASE + "/login", data={"nonce": nonce, "response": response}, timeout=TIMEOUT)
        body = r.text.lower()
        state = "LOCKED" if "locked" in body else f"HTTP {r.status_code}, attempt counted"
        print(f"  wrong login {i}: {state}")
    print("\nIf the last line says LOCKED, the 3-strike lock works.")
    print("Unlock over USB (docs/readme.md > Unlock After 3 Wrong Passwords) to use the Pico again.")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else ""
    if mode == "flood":
        flood(int(sys.argv[2]) if len(sys.argv) > 2 else 200)
    elif mode == "lockout":
        lockout()
    else:
        sys.exit("Usage: py scripts/pico_test.py flood [count] | lockout")
