import getpass
import hashlib
import os
import secrets
import sys

ENV_PATH = ".env"
MIN_LENGTH = 6
MAX_LENGTH = 256  # same as maxlength in templates/login.html


def update_env_file(filepath, updates):
    lines = []
    if os.path.exists(filepath):
        with open(filepath, "r", encoding="utf-8") as f:
            lines = f.readlines()

    found = set()
    new_lines = []

    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in updates:
                new_lines.append(f"{key}={updates[key]}\n")
                found.add(key)
                continue
        new_lines.append(line)

    # Ensure trailing newline before appending missing keys
    if new_lines and not new_lines[-1].endswith("\n"):
        new_lines[-1] += "\n"

    for key, val in updates.items():
        if key not in found:
            new_lines.append(f"{key}={val}\n")

    with open(filepath, "w", encoding="utf-8") as f:
        f.writelines(new_lines)


def main():
    if len(sys.argv) > 1:
        # PowerShell may save typed commands, and a password with spaces would be cut off
        sys.exit("Error: do not put the password in the command. Run: py scripts/pin-gen.py")

    print(f"Choose a login password: {MIN_LENGTH} to {MAX_LENGTH} letters, digits, spaces or symbols.")
    print("What you type stays hidden.")
    pin = getpass.getpass("New password: ")

    if not MIN_LENGTH <= len(pin) <= MAX_LENGTH:
        sys.exit(f"Error: use {MIN_LENGTH} to {MAX_LENGTH} characters. You typed {len(pin)}.")
    # Phones and PCs can encode other letters differently, and then the login would fail
    if not all(32 <= ord(c) <= 126 for c in pin):
        sys.exit("Error: use only English letters, digits, spaces and common symbols.")
    if pin != pin.strip():
        sys.exit("Error: do not start or end with a space.")
    if getpass.getpass("Type it again: ") != pin:
        sys.exit("Error: the two passwords are different. Nothing was changed.")
    if len(pin) < 16:
        print("Tip: 16 or more characters is much safer, for example 5 random words.")

    salt = secrets.token_hex(16)
    pin_hash = hashlib.sha256((salt + pin).encode("utf-8")).hexdigest()

    update_env_file(ENV_PATH, {"PIN_SALT": salt, "PIN_HASH": pin_hash})
    print(f"Updated PIN_SALT and PIN_HASH in {ENV_PATH}")


if __name__ == "__main__":
    main()