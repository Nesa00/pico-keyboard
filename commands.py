import time
import usb_hid

from adafruit_hid.keyboard import Keyboard
from adafruit_hid.keyboard_layout_us import KeyboardLayoutUS
from adafruit_hid.keycode import Keycode
from adafruit_hid.consumer_control import ConsumerControl
from adafruit_hid.consumer_control_code import ConsumerControlCode

keyboard = Keyboard(usb_hid.devices)
layout = KeyboardLayoutUS(keyboard)
cc = ConsumerControl(usb_hid.devices)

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
    "CH_UP": Keycode.PAGE_UP,
    "CH_DOWN": Keycode.PAGE_DOWN,
}


def run_in_cmd(command_str="", admin=False):
    keyboard.send(Keycode.GUI, Keycode.R)
    time.sleep(1)
    layout.write("cmd")
    if admin:
        keyboard.send(Keycode.CONTROL, Keycode.SHIFT, Keycode.ENTER)
        time.sleep(1.5)
        keyboard.send(Keycode.LEFT_ARROW)
        time.sleep(0.2)
        keyboard.send(Keycode.ENTER)
    else:
        keyboard.send(Keycode.ENTER)
    time.sleep(1)
    if command_str:
        layout.write(command_str)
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
    time.sleep(1)
    layout.write("cleanmgr")
    keyboard.send(Keycode.ENTER)


def cmd_task_manager():
    keyboard.send(Keycode.CONTROL, Keycode.SHIFT, Keycode.ESCAPE)


def cmd_lock_pc():
    keyboard.send(Keycode.GUI, Keycode.L)


def cmd_admin():
    run_in_cmd("", admin=True)


cmd_list = {
    "CMD001": {
        "desc": "Display full network configuration",
        "cmd": cmd_ipconfig,
    },
    "CMD002": {
        "desc": "Check Windows Updates",
        "cmd": cmd_windows_update,
    },
    "CMD003": {
        "desc": "Upgrade all installed apps (winget)",
        "cmd": cmd_upgrade_apps,
    },
    "CMD004": {
        "desc": "Clean user temporary files",
        "cmd": cmd_clean_temp,
    },
    "CMD005": {
        "desc": "Flush DNS resolver cache",
        "cmd": cmd_flush_dns,
    },
    "CMD006": {
        "desc": "Open Windows Disk Cleanup",
        "cmd": cmd_disk_cleanup,
    },
    "CMD007": {
        "desc": "Open Task Manager",
        "cmd": cmd_task_manager,
    },
    "CMD008": {
        "desc": "Lock Windows PC",
        "cmd": cmd_lock_pc,
    },
    "CMD009": {
        "desc": "Open Command Prompt as Admin",
        "cmd": cmd_admin,
    },
}


def execute_command(command_id):
    command = cmd_list.get(command_id)
    if command is None:
        return False
    try:
        command["cmd"]()
        return True
    except Exception as error:
        print("Command failed:", error)
        return False


def type_text(text, press_enter=False):
    try:
        safe_text = "".join(c for c in text if 32 <= ord(c) <= 126 or c == "\n")
        if safe_text:
            layout.write(safe_text)
        if press_enter:
            keyboard.send(Keycode.ENTER)
        return True
    except Exception as error:
        print("Type failed:", error)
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