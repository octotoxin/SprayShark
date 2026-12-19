# ESP32-S3–RoboClaw Motor Interface

## Purpose and endpoints

This document describes how the ESP32-S3 sends drive-motor commands to the
RoboClaw. It is separate from the Pi–ESP32 USB serial protocol and from the
Raspberry Pi BLE interface. The ESP32 owns the drive outputs; the Pi does not
communicate directly with the RoboClaw.

## Current firmware configuration

| Setting | Configured value |
|---|---|
| Library | Basicmicro Arduino library (`Basicmicro.h`) |
| Protocol | RoboClaw Packet Serial |
| Address | `0x80` |
| Baud rate | `38400` |
| Serial format | 8N1 |
| ESP32 UART | Hardware UART 2 (`HardwareSerial(2)`) |
| ESP32 RX GPIO | 16 |
| ESP32 TX GPIO | 17 |

These are the values configured in `firmware/esp32/roboclaw.cpp`. The hardware
pinout document identifies the combined wiring as proposed; verify the
RoboClaw address, baud rate, signal levels, and actual connections before
operating the robot.

## Drive command mapping

For each movement command, the ESP32 applies the same signed duty value to
motor channels 1 and 2 using `DutyM1M2(address, m1, m2)`. The configured duty
magnitude is `20000`.

| Pi-to-ESP32 command | ESP32 operation | M1 duty | M2 duty |
|---|---|---:|---:|
| `FORWARD` | `roboclawForward()` | `-20000` | `-20000` |
| `BACKWARD` | `roboclawBackward()` | `+20000` | `+20000` |
| `STOP` | `roboclawStop()` | `0` | `0` |

The forward/backward duty signs were reversed in the ESP32 implementation
while retaining the logical command names and the Pi–ESP32 serial contract.
The current code therefore associates logical `FORWARD` with negative duty
and logical `BACKWARD` with positive duty on both channels. The actual
physical travel direction depends on motor wiring and controller channel
orientation; this mapping has not been confirmed by a physical drive test.
Test at low risk and verify the direction before normal operation.

`STOP` also stops the steering actuator through the ESP32 command handler.
The 1500 ms ESP32 command-activity timeout calls both the drive stop and
actuator stop functions if command activity ceases.

## Initialization and stop behavior

At startup, `roboclawInit()` starts UART 2 with the configured baud rate,
8N1 framing, RX GPIO 16, and TX GPIO 17, then sends zero duty to both channels.
`roboclawStop()` sends zero duty to both motor channels.

The Pi's logical movement commands and their serial responses are specified in
[`pi_esp32_serial.md`](pi_esp32_serial.md). This document specifies only the
ESP32-to-RoboClaw operation and its current firmware mapping.

## Implementation and verification

- Configuration and movement functions: `firmware/esp32/roboclaw.cpp`
- Serial command dispatch: `firmware/esp32/communication.cpp`
- Independent command timeout: `firmware/esp32/safety.cpp`
- Wiring notes: [`../hardware/roboclaw_pinout.md`](../hardware/roboclaw_pinout.md)
  and [`../hardware/esp32_pinout.md`](../hardware/esp32_pinout.md)

Arduino CLI compilation checks firmware buildability, not the physical
direction of travel, RoboClaw configuration, UART wiring, or motor response.
