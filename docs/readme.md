# Pico W Web Remote

A standalone Wi-Fi remote control and USB HID keyboard for Windows PCs and TVs, powered by a Raspberry Pi Pico W running CircuitPython.

## Features

* **TV Remote:** Live text search, Volume +/-, Mute, D-Pad navigation, and media playback controls.
* **Commands:** Run custom Windows macros from `macros.py` and inspect each command's Python source code in-app.
* **Keyboard:** Type full text blocks and send quick keys (`Win + R`, `Tab`, `Esc`, `Shift`, etc.).
* **QR Sharing:** Built-in QR codes for Wi-Fi connection, Hostname, and IP address.
* **Security:** One-time nonce login, AES-128-CTR encrypted POST commands, and a 3-strike NVM lockout.

## Setup

> **First time setting up the Pico W?** Follow the [CircuitPython Installation Guide](circuit-python-install.md) first.

1. Copy all project files (`main.py`, `macros.py`, `boot.py`, and the `/templates/` folder) to your Pico W (`CIRCUITPY` drive).
2. Copy `.env.example` to `.env` and set your Wi-Fi credentials (`AP_SSID`, `AP_PASSWORD`, `AP_HOSTNAME`, etc.). `AP_PASSWORD` must have at least 12 characters; replace the example value. 16 or more random characters are recommended.
3. Set your login password (required), 6 to 256 characters. Use 16 or more, for example 5 random words: a short one can be guessed by someone on the Pico's Wi-Fi. Do not reuse the Wi-Fi password. This writes `PIN_SALT` and `PIN_HASH` into `.env`:

```bash
py scripts/pin-gen.py
```
*(Type the password twice when asked; it stays hidden. Do not put it in the command: PowerShell may save typed commands.)*

4. Copy `.env` to the root of your Pico W, safely eject, and plug it into your PC or TV.

## How to Use

1. **Connect to Wi-Fi:** Join the Pico W's Wi-Fi network (`AP_SSID`) from your phone.
2. **Open the Remote:** Go to `http://<AP_HOSTNAME>.<AP_TLD>` (or `http://<AP_IP>`, by default `http://192.168.0.1`) in your browser.
3. **Log In:** Enter your login password to unlock the controls.
4. **Share:** Tap **Share** in the top-right corner to show QR codes for joining the Wi-Fi or opening the web interface on another device. The Wi-Fi code contains the password, so share it only with people you would trust with the PC.
5. **Stop or Kill:** Both buttons are in the top bar.
   * **Stop** ends the current typing or command and releases held keys, without a reboot. Up to 20 more characters may still be typed. It does not close programs already started on the PC. If you stop a command halfway, close its command window: the half-typed text is still there, and pressing Enter would run it.
   * **Kill** reboots the Pico immediately. You need to log in again afterwards.
6. **USB Drive:** The Settings tab has a **USB Drive** panel showing whether the drive is currently on or off, with **Enable** and **Disable** buttons. The drive is hidden by default. Enabling it shows the `CIRCUITPY` drive, including `.env` with your Wi-Fi password and PIN hash, to whatever PC the Pico is plugged into. Either button reboots the Pico and logs you out, because the drive's state is fixed at boot.

## Maintenance & Recovery

`boot.py` hides the `CIRCUITPY` USB drive and sets the filesystem to read-only unless the Settings tab's **USB Drive** toggle has enabled it (the flag is stored in NVM; hidden is the default, including on blank or wiped NVM). Safe mode and `scripts/upload.bat` always expose the drive regardless of the toggle. When the drive is hidden, plug the Pico W into your PC and run `scripts/terminal.bat` to open the USB Serial REPL (`>>>`).

* **Shortcuts:** `Ctrl+C` enters the REPL, `Ctrl+D` soft-reboots, and `Ctrl+Q` exits the terminal.

### Updating the Pico

Run `scripts/upload.bat`. It enters safe mode, waits for the Pico's drive, copies the project files (including `.env` and `lib/`) and reboots. It expects drive `E:` named `KEYBOARD`. If your letter differs, change `DRIVE` at the top of the file. If your drive still has the default name `CIRCUITPY`, rename it to `KEYBOARD` or change the name under `:is_pico`.

### The Wi-Fi Network Does Not Appear

Run `scripts/terminal.bat` and read the message:

* **`WI-FI NOT STARTED`** (repeats every 5 seconds): the Wi-Fi password in `.env` is missing or too short, or the login password is not set. Correct `.env` on the PC (see [Setup](#setup)), close the terminal and run `scripts/upload.bat`.
* **`SYSTEM LOCKED IN NVM`** (printed once at startup): 3 wrong passwords were entered. See "Unlock After 3 Wrong Passwords" below.

### Common REPL Commands

* **Edit Files (Enter Safe Mode):**
  ```python
  import microcontroller
  microcontroller.on_next_reset(microcontroller.RunMode.SAFE_MODE)
  microcontroller.reset()
  ```
  *(The `CIRCUITPY` drive will reappear. Reboot when done to return to normal mode.)*

* **Unlock After 3 Wrong Passwords:**
  ```python
  import microcontroller
  microcontroller.nvm[1040:1043] = b"\x00\x00\x00"
  microcontroller.reset()
  ```

* **Wipe All NVM (Lockout + History):**
  ```python
  import microcontroller
  microcontroller.nvm[0:len(microcontroller.nvm)] = bytes(len(microcontroller.nvm))
  microcontroller.reset()
  ```