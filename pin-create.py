import hashlib
import os
import secrets
import sys

ENV_PATH = ".env"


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
        pin = sys.argv[1].strip()
    else:
        pin = input("Enter new 6-digit PIN: ").strip()

    if not (pin.isdigit() and len(pin) == 6):
        print("Error: PIN must be exactly 6 digits.")
        sys.exit(1)

    salt = secrets.token_hex(16)
    pin_hash = hashlib.sha256((salt + pin).encode("utf-8")).hexdigest()

    update_env_file(ENV_PATH, {"PIN_SALT": salt, "PIN_HASH": pin_hash})
    print(f"Updated PIN_SALT and PIN_HASH in {ENV_PATH}")


if __name__ == "__main__":
    main()