# Pico W Web Remote

A standalone Wi-Fi remote control and USB HID keyboard for Windows PCs and TVs, powered by a Raspberry Pi Pico W running CircuitPython.

## Features

* **TV Remote:** Live text search, CH +/-, Volume +/-, Mute, D-Pad navigation, and media playback controls.
* **Commands:** Run custom Windows macros from `commands.py` and inspect each command's Python source code in-app.
* **Keyboard:** Type full text blocks and send quick keys (`Win + R`, `Tab`, `Esc`, `Shift`, etc.).
* **QR Sharing:** Built-in QR codes for Wi-Fi connection, Hostname, and IP address.
* **Security:** One-time nonce login, AES-128-CTR encrypted POST commands, and a 3-strike NVM lockout.

## Setup

> **First time setting up the Pico W?** Follow the [CircuitPython Installation Guide](circuit-python-install.md) first.

1. Copy all project files (`main.py`, `commands.py`, `boot.py`, and the `/templates/` folder) to your Pico W (`CIRCUITPY` drive).
2. Copy `.env.example` to `.env` and set your Wi-Fi credentials (`AP_SSID`, `AP_PASSWORD`, `AP_HOSTNAME`, etc.).
3. Generate and automatically write `PIN_SALT` and `PIN_HASH` into `.env`:

```bash
py pin-create.py <6-digit-pin>
```
*(Or run `py pin-create.py` without arguments to enter your 6-digit PIN via prompt.)*

4. Copy `.env` to the root of your Pico W, safely eject, and plug it into your PC or TV.

## How to Use

1. **Connect to Wi-Fi:** Join the Pico W's Wi-Fi network (`AP_SSID`) from your phone.
2. **Open the Remote:** Go to `http://<AP_HOSTNAME>.<AP_TLD>` (or `http://192.168.4.1`) in your browser.
3. **Log In:** Enter your 6-digit PIN to unlock the controls.
4. **Share:** Tap **Share** in the top-right corner to show QR codes for joining the Wi-Fi or opening the web interface on another device.

## Maintenance & Recovery

If `boot.py` hides the `CIRCUITPY` USB drive and sets the filesystem to read-only, plug the Pico W into your PC and run `scripts/terminal.bat` to open the USB Serial REPL (`>>>`).

* **Shortcuts:** `Ctrl+C` enters the REPL, `Ctrl+D` soft-reboots, and `Ctrl+Q` exits the terminal.

### Common REPL Commands

* **Edit Files (Enter Safe Mode):**
  ```python
  import microcontroller
  microcontroller.on_next_reset(microcontroller.RunMode.SAFE_MODE)
  microcontroller.reset()
  ```
  *(The `CIRCUITPY` drive will reappear. Reboot when done to return to normal mode.)*

* **Unlock After 3 Wrong PINs:**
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