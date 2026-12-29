import time
import random
import usb_hid

from adafruit_hid.keyboard import Keyboard
from adafruit_hid.keyboard_layout_us import KeyboardLayoutUS
from adafruit_hid.keycode import Keycode
from adafruit_hid.consumer_control import ConsumerControl
from adafruit_hid.consumer_control_code import ConsumerControlCode

keyboard = Keyboard(usb_hid.devices)
layout = KeyboardLayoutUS(keyboard)
cc = ConsumerControl(usb_hid.devices)

CHARS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
TYPE_CHUNK = 20
_poll_cb = None


class StopMacro(Exception):
    pass


def set_poll_callback(cb):
    global _poll_cb
    _poll_cb = cb


def macro_sleep(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if _poll_cb and _poll_cb():
            raise StopMacro()
        time.sleep(0.02)


SPECIAL_KEYS = {
    "ENTER": (Keycode.ENTER,),
    "TAB": (Keycode.TAB,),
    "BACKSPACE": (Keycode.BACKSPACE,),
    "ESC": (Keycode.ESCAPE,),
    "WIN_R": (Keycode.GUI, Keycode.R),
    "UP": (Keycode.UP_ARROW,),
    "DOWN": (Keycode.DOWN_ARROW,),
    "LEFT": (Keycode.LEFT_ARROW,),
    "RIGHT": (Keycode.RIGHT_ARROW,),
    "LSHIFT": (Keycode.LEFT_SHIFT,),
}

MEDIA_KEYS = {
    "VOL_UP": ConsumerControlCode.VOLUME_INCREMENT,
    "VOL_DOWN": ConsumerControlCode.VOLUME_DECREMENT,
    "MUTE": ConsumerControlCode.MUTE,
    "HOME": 0x0223,
    "STOP": 0x00B7,
    "PREV": ConsumerControlCode.SCAN_PREVIOUS_TRACK,
    "PLAY_PAUSE": ConsumerControlCode.PLAY_PAUSE,
    "NEXT": ConsumerControlCode.SCAN_NEXT_TRACK,
    "CH_UP": 0x009C,
    "CH_DOWN": 0x009D,
}


def check_stop():
    if _poll_cb and _poll_cb():
        raise StopMacro()


def write_text(text):
    for i in range(0, len(text), TYPE_CHUNK):
        # Only between chunks: a route may type one chunk, and must not poll the server
        if i:
            check_stop()
        layout.write(text[i : i + TYPE_CHUNK])


def run_in_cmd(command_str="", admin=False):
    keyboard.send(Keycode.GUI, Keycode.R)
    macro_sleep(1)
    layout.write("cmd")
    if admin:
        keyboard.send(Keycode.CONTROL, Keycode.SHIFT, Keycode.ENTER)
        macro_sleep(1.5)
        keyboard.send(Keycode.LEFT_ARROW)
        macro_sleep(0.2)
        keyboard.send(Keycode.ENTER)
    else:
        keyboard.send(Keycode.ENTER)
    macro_sleep(1)
    if command_str:
        write_text(command_str)
        check_stop()  # last chance before Enter runs the command
        keyboard.send(Keycode.ENTER)


def cmd_ipconfig():
    run_in_cmd("ipconfig /all")


def cmd_windows_update():
    run_in_cmd("usoclient StartInteractiveScan & echo Update scan started.")


def cmd_upgrade_apps():
    run_in_cmd(
        "winget upgrade --all --include-unknown --accept-package-agreements --accept-source-agreements",
        admin=True,
    )


def cmd_clean_temp():
    run_in_cmd("del /q /f /s %TEMP%\\*")


def cmd_flush_dns():
    run_in_cmd("ipconfig /flushdns")


def cmd_disk_cleanup():
    keyboard.send(Keycode.GUI, Keycode.R)
    macro_sleep(1)
    layout.write("cleanmgr")
    keyboard.send(Keycode.ENTER)


def cmd_task_manager():
    keyboard.send(Keycode.CONTROL, Keycode.SHIFT, Keycode.ESCAPE)


def cmd_lock_pc():
    keyboard.send(Keycode.GUI, Keycode.L)


def cmd_admin():
    run_in_cmd("", admin=True)


def write_forever():
    while True:
        layout.write(random.choice(CHARS))
        macro_sleep(0.05)


cmd_list = {
    "Windows": {
        "ipconfig": {
            "desc": "Display full network configuration",
            "cmd": cmd_ipconfig,
        },
        "Update system": {
            "desc": "Check Windows Updates",
            "cmd": cmd_windows_update,
        },
        "Update Apps": {
            "desc": "Upgrade all installed apps (winget)",
            "cmd": cmd_upgrade_apps,
            "admin": True,  # the page asks before running it
        },
        "Clean TMP": {
            "desc": "Clean user temporary files",
            "cmd": cmd_clean_temp,
        },
        "Flush DNS": {
            "desc": "Flush DNS resolver cache",
            "cmd": cmd_flush_dns,
        },
        "Task Manager": {
            "desc": "Open Task Manager",
            "cmd": cmd_task_manager,
        },
        "Lock PC": {
            "desc": "Lock Windows PC",
            "cmd": cmd_lock_pc,
        },
        "Admin CMD": {
            "desc": "Open Command Prompt as Admin",
            "cmd": cmd_admin,
            "admin": True,
        },
    },
    "Linux": {
        "Lock PC": {
            "desc": "Lock PC",
            "cmd": cmd_lock_pc,
        },
    },
    "Test": {
        "Write Forever": {
            "desc": "Type random letters & numbers (100ms loop)",
            "cmd": write_forever,
        },
    },
}


def find_cmd(command_id):
    for group in cmd_list.values():
        if command_id in group:
            return group[command_id]
    return None


def execute_command(command_id):
    command = find_cmd(command_id)
    if command is None:
        return False
    try:
        command["cmd"]()
        return True
    except StopMacro:
        release_all_keys()
        return False
    except Exception as error:
        print("Command failed:", error)
        return False


def type_text(text, press_enter=False):
    try:
        safe_text = "".join(c for c in text if 32 <= ord(c) <= 126 or c == "\n")
        write_text(safe_text)
        if press_enter:
            check_stop()  # only here: routes never ask for Enter, so they never poll
            keyboard.send(Keycode.ENTER)
        return True
    except StopMacro:
        release_all_keys()
        return False
    except Exception as error:
        print("Type failed:", error)
        return False


def erase_text(count):
    try:
        for i in range(count):
            # Same rule as write_text(): no poll within the first chunk
            if i and i % TYPE_CHUNK == 0:
                check_stop()
            keyboard.send(Keycode.BACKSPACE)
        return True
    except StopMacro:
        release_all_keys()
        return False
    except Exception as error:
        print("Erase failed:", error)
        return False


def send_special_key(key_name):
    combo = SPECIAL_KEYS.get(key_name)
    if not combo:
        return False
    try:
        keyboard.send(*combo)
        return True
    except Exception as error:
        print("Key failed:", error)
        return False


def send_media_key(key_name):
    code = MEDIA_KEYS.get(key_name)
    if code is None:
        return False
    try:
        cc.send(code)
        return True
    except Exception as error:
        print("Media key failed:", error)
        return False


def press_key(key_name):
    combo = SPECIAL_KEYS.get(key_name)
    if not combo:
        return False
    try:
        keyboard.press(*combo)
        return True
    except Exception as error:
        print("Press failed:", error)
        return False


def release_key(key_name):
    combo = SPECIAL_KEYS.get(key_name)
    if not combo:
        return False
    try:
        keyboard.release(*combo)
        return True
    except Exception as error:
        print("Release failed:", error)
        return False


def release_all_keys():
    try:
        keyboard.release_all()
        return True
    except Exception as error:
        print("Release all failed:", error)
        return False