# SprayShark Software Architecture

## Overview

SprayShark uses a Raspberry Pi application for operator input and high-level
control, and ESP32-S3 firmware for hardware-facing control and local safety
behavior. The Pi and ESP32 are deployed independently and communicate over USB
serial. The ESP32 communicates separately with the RoboClaw motor controller
over UART. These are distinct interfaces; their detailed contracts are
documented under [`interfaces/`](interfaces/).

## Raspberry Pi application

The application entry point is `firmware/rpi/main.py`. It opens the ESP32
serial interface, verifies it with `PING`/`PONG`, creates the robot controller,
and selects an operator-control mode:

- BLE is the default mode. The Pi advertises as `SprayShark` and receives
  Dabble Gamepad writes. Run `main.py --mode ble` to select it explicitly.
- `--mode terminal` selects the optional text-command interface.
- `--port` selects the ESP32 serial device. If omitted, the application uses
  `SPRAYSHARK_SERIAL_PORT`, or `/dev/ttyACM0` when that environment variable is
  unset.

`components/bluetooth.py` parses Dabble packets and reports the current held
button set. It does not issue serial commands directly. `robot_controller.py`
maps the independent drive and actuator states to ESP32 commands. This allows
one D-pad input for drive and one for the actuator to be active together.
`components/esp32_interface.py` owns serial transport, command validation, and
response checking.

The current Dabble mapping is Up to forward, Down to backward, Left to actuator
left, and Right to actuator right. Triangle toggles the pump on each new press;
the pump state is independent of the D-pad movement and remains unchanged when
Triangle is released.

## ESP32-S3 firmware

`firmware/esp32/esp32.ino` initializes the actuator, spray pump output,
RoboClaw connection, safety monitor, and USB serial command handler, then
processes serial input and safety checks in its loop.

`communication.cpp` parses the Pi's newline-terminated commands. It dispatches
drive commands to `roboclaw.cpp`, actuator commands to `actuator.cpp`, and
pump commands to `spraying.cpp`. `STOP` stops the drive motors and actuator.
`safety.cpp` independently stops the drive motors, actuator, and pump if
command activity has been absent for its configured timeout.

The current main loop does not initialize or invoke the encoder module.

## Control and safety boundaries

The Pi handles the BLE protocol, operator input, and coordination of concurrent
drive and actuator states. The ESP32 owns hardware outputs and its own
command-timeout stop behavior. Pi-side BLE input and disconnect handling
provide an additional stop request; they do not replace the ESP32 timeout.

The serial `STOP` command stops both the drive motors and actuator. To stop one
axis while keeping the other active, the Pi controller sends `STOP` and then
reapplies the still-requested axis. A serial or hardware failure can prevent
the Pi from confirming that a stop command took effect, so software behavior
and compilation alone do not verify physical safety.

## Related documentation

- [`interfaces/dabble_bluetooth.md`](interfaces/dabble_bluetooth.md) — BLE
  service, Dabble packet format, button mappings, and BLE failure handling.
- [`interfaces/pi_esp32_serial.md`](interfaces/pi_esp32_serial.md) — Pi to
  ESP32 USB serial commands, responses, and timing.
- [`interfaces/esp32_roboclaw.md`](interfaces/esp32_roboclaw.md) — ESP32 to
  RoboClaw configuration and motor output mapping.
- [`hardware/esp32_pinout.md`](hardware/esp32_pinout.md) and
  [`hardware/roboclaw_pinout.md`](hardware/roboclaw_pinout.md) — documented
  wiring information and hardware assumptions.
