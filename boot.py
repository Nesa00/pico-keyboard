import microcontroller
import storage

# USB drive stays hidden unless the web toggle set the flag (NVM 1050-1052, magic "UB", byte 1052 == 1).
# Default / blank / wiped NVM => hidden, the secure default.
try:
    enabled = (bytes(microcontroller.nvm[1050:1052]) == b"UB" and microcontroller.nvm[1052] == 1)
except Exception:
    enabled = False
if not enabled:
    storage.disable_usb_drive()
    storage.remount("/", readonly=True)
