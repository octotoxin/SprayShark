# Raspberry Pi–ESP32 Serial Interface

## 1. Purpose and Topology

The Raspberry Pi sends movement commands to the ESP32 over USB serial. The
ESP32 dispatches them to the actuator or RoboClaw motor-control code and sends
one line of acknowledgement for supported commands. Dabble input and its BLE
transport are documented in [dabble_bluetooth.md](dabble_bluetooth.md).

## 2. Serial Configuration

| Setting | Value |
|---|---|
| Raspberry Pi device | `/dev/ttyACM0` by default |
| Port override | `--port` or `SPRAYSHARK_SERIAL_PORT` (the option takes precedence) |
| Baud rate | 115200 |
| Format | ASCII command and response lines |
| Line ending | Newline (`\n`); ESP32 also accepts CRLF |
| Direction | Bidirectional |

Each command and response is one newline-terminated line. The Pi opens the
serial port with a one-second read and write timeout.

## 3. Startup Handshake

Before advertising over BLE, the Pi sends `PING` and requires `PONG` within one
second. A timeout or any other response fails application initialization.

```text
Pi -> ESP32: PING\n
ESP32 -> Pi: PONG\n
```

## 4. Commands and Responses

| Pi command | ESP32 response | Effect |
|---|---|---|
| `FORWARD` | `MOVING_FORWARD` | Sets both drive motors' target duty forward |
| `BACKWARD` | `MOVING_BACKWARD` | Sets both drive motors' target duty in reverse |
| `LEFT` | `ACTUATOR_LEFT` | Drives the actuator left |
| `RIGHT` | `ACTUATOR_RIGHT` | Drives the actuator right |
| `STOP` | `STOPPED` | Stops the actuator and sets drive motor target duty to zero |

Commands are uppercase ASCII strings followed by `\n`. `LEFT` and `RIGHT`
control the actuator; they are not drive steering commands. The ESP32 also
accepts `ACTUATOR,LEFT`, `ACTUATOR,RIGHT`, and `ACTUATOR,STOP` as compatibility
aliases, but the Pi sends the unprefixed command forms in the table.

An acknowledgement confirms that the ESP32 processed the command; it does not
confirm physical movement or that a motor reached its target. Actuator travel
is bounded by its internal limit switches; the Pi does not read their state.
`STOP` stops the actuator and ramps the drive-motor target to zero during
normal operation. The ESP32 motor ramp uses a nominal 20 ms update interval
and changes duty by up to 546 counts per update.

## 5. Dabble Dispatch and Command Refresh

The Pi maps one active Dabble D-pad direction to one serial command:

| Dabble direction | Serial command |
|---|---|
| Up | `FORWARD` |
| Down | `BACKWARD` |
| Left | `LEFT` |
| Right | `RIGHT` |
| Released, conflicting, or unsupported direction bits | `STOP` |

The Pi sends a changed direction immediately and repeats an active direction
every 500 ms. A release frame dispatches `STOP`; holding a button has no
two-second software cutoff. When switching between drive commands and actuator
commands, the Pi sends `STOP` before the new command.

## 6. Watchdog and Input Handling

The ESP32 command watchdog expires after 1500 ms without a complete
newline-terminated serial line. On timeout, firmware stops the actuator and
immediately emergency-stops the drive motors. The Pi's 500 ms refresh is
intended to keep this watchdog active while a Dabble direction is held.

The watchdog cannot stop motion if the Pi continues refreshing a latched
direction after an undetected BLE disconnect. See the connection-tracking
limitation in [dabble_bluetooth.md](dabble_bluetooth.md).

Unsupported commands produce no response. Serial lines that exceed the ESP32
command buffer are discarded through the next newline and produce no response.

## 7. Implementation References

- Pi startup and Dabble direction dispatch: `firmware/rpi/main.py`
- Pi command strings, response checks, and serial settings: `firmware/rpi/components/esp32_interface.py`
- Pi controller startup handshake: `firmware/rpi/robot_controller.py`
- ESP32 command parser and dispatch: `firmware/esp32/communication.cpp`
- ESP32 command watchdog: `firmware/esp32/safety.cpp`
- ESP32 control loop and motor ramp updates: `firmware/esp32/esp32.ino`, `firmware/esp32/roboclaw.cpp`
