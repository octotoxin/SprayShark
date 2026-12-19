# Raspberry Pi–ESP32 USB Serial Protocol

## Purpose and endpoints

This document defines the USB serial contract between the Raspberry Pi
application and ESP32-S3 firmware. It is independent of the Dabble BLE
interface and the ESP32-to-RoboClaw UART interface.

The Pi sends newline-terminated ASCII commands and reads one newline-terminated
ASCII response for each supported command. The Pi uses the protocol in both
BLE and terminal control modes.

## Serial configuration

| Setting | Value |
|---|---|
| Pi device default | `/dev/ttyACM0` |
| Baud rate | `115200` |
| Character format | 8N1 (serial library default) |
| Encoding | ASCII |
| Command terminator | Line feed (`\n`) |
| Pi response timeout | 1 second |

Select another Pi serial device with `--port DEVICE` or the
`SPRAYSHARK_SERIAL_PORT` environment variable. The command-line option takes
precedence; the default is used if neither is supplied.

## Commands and responses

| Command from Pi | ESP32 response | Operation |
|---|---|---|
| `PING` | `PONG` | Startup check and BLE-mode heartbeat |
| `FORWARD` | `MOVING_FORWARD` | Drive both RoboClaw channels in the configured forward direction |
| `BACKWARD` | `MOVING_BACKWARD` | Drive both RoboClaw channels in the configured backward direction |
| `LEFT` | `ACTUATOR_LEFT` | Drive the actuator left |
| `RIGHT` | `ACTUATOR_RIGHT` | Drive the actuator right |
| `PUMP,ON` | `PUMP_ON` | Turn on the spray pump relay |
| `PUMP,OFF` | `PUMP_OFF` | Turn off the spray pump relay |
| `STOP` | `STOPPED` | Stop both drive motors and the actuator |

The ESP32 also accepts `ACTUATOR,LEFT`, `ACTUATOR,RIGHT`, and
`ACTUATOR,STOP` as aliases for the corresponding actuator commands. The
current Pi application sends the short forms in the table.

Example startup exchange:

```text
Pi -> ESP32: PING\n
ESP32 -> Pi: PONG\n
```

The Pi requires `PONG` within one second during startup. Any missing or
unexpected response fails initialization. Each movement, actuator, or pump
request also requires its matching response within one second.

## Stop semantics and concurrent controls

`STOP` stops both drive motors and the actuator; it does not change the pump
state. The Pi controller tracks the requested drive and actuator states
separately. When BLE releases one axis but the other remains held, the Pi
sends `STOP`, then reapplies the still-active axis. For example, releasing Up
while continuing to hold Left stops both outputs momentarily and then sends
`LEFT` to resume the actuator. The Pi requests `PUMP,OFF` during initialization,
on BLE disconnect or invalid input, and on application shutdown.

In BLE mode, the Pi sends `PING` every 500 ms while it considers a BLE client
connected/subscribed. The ESP32 command-activity timeout is 1500 ms; when it
expires, ESP32 safety code stops the drive motors, actuator, and pump. This
embedded stop is independent of a Pi stop request. See
[`dabble_bluetooth.md`](dabble_bluetooth.md) for the current limits of BLE
input-staleness detection.

## Parsing and errors

The ESP32 processes complete newline-terminated lines. It removes an optional
carriage return before dispatch. A line exceeding the command buffer capacity
is discarded through its next newline. Unsupported commands produce no
response; consequently, the Pi reports a response timeout if it sends one.

The ESP32 refreshes its command-activity timer when processing a completed
line before command dispatch. The timeout implementation and value are defined
by the ESP32 firmware, not negotiated over this serial interface.

## Implementation references

- Pi serial transport, command validation, and response checking:
  `firmware/rpi/components/esp32_interface.py`
- Pi control coordination: `firmware/rpi/robot_controller.py`
- Pi mode and port selection: `firmware/rpi/main.py`
- ESP32 command parser and dispatcher: `firmware/esp32/communication.cpp`
- ESP32 timeout: `firmware/esp32/safety.cpp`
- RoboClaw drive output mapping:
  [`esp32_roboclaw.md`](esp32_roboclaw.md)
- Automated serial and application tests:
  `firmware/rpi/tests/test_ping.py`

Compilation and mocked serial tests verify software behavior, not physical
serial wiring, motor direction, actuator motion, or stop performance.
