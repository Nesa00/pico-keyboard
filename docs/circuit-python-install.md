# Installing CircuitPython on Raspberry Pi Pico W

This guide covers flashing CircuitPython onto a Raspberry Pi Pico W and installing the required libraries for the remote control project.

## 1. Download CircuitPython Firmware

1. Go to the official [CircuitPython Pico W download page](https://circuitpython.org/board/raspberry_pi_pico_w/).
2. Download the latest stable **`.uf2`** file (e.g., CircuitPython 9.x).

## 2. Flash the Pico W

1. **Unplug** the Pico W from your PC.
2. Press and **hold** the white **`BOOTSEL`** button on the board.
3. While holding the button, **plug the Pico W** into your PC using a data-capable USB cable.
4. Release the `BOOTSEL` button once a new drive named **`RPI-RP2`** appears on your computer.
5. Drag and drop (copy) the downloaded **`.uf2`** file onto the `RPI-RP2` drive.
6. The Pico W will automatically reboot and reappear as a new USB drive named **`CIRCUITPY`**.

## 3. Install Required Libraries

1. Go to the [CircuitPython Libraries page](https://circuitpython.org/libraries) and download the **Library Bundle** that matches your installed CircuitPython version (e.g., `9.x`).
2. Extract the downloaded `.zip` archive on your PC.
3. Open the extracted `lib` folder and copy the following folders into the **`CIRCUITPY/lib/`** folder on your Pico W:
   * `adafruit_hid`
   * `adafruit_httpserver`

*(Create the `lib` folder on `CIRCUITPY` if it does not already exist.)*

## 4. Next Steps

Once `CIRCUITPY` is ready with both libraries in `/lib/`, follow the **Setup** section in `README.md` to copy the project files, configure `.env`, and set your login password.