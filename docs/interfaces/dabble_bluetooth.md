# Dabble Gamepad over Bluetooth LE

## Purpose and endpoints

This document describes the Bluetooth Low Energy (BLE) interface between the
Dabble app's Gamepad module and the SprayShark Raspberry Pi application. The Pi
is the BLE peripheral/GATT server; the phone is the central and writes
Gamepad packets to the Pi. This interface is separate from the Pi–ESP32 USB
serial protocol.

The Pi application uses Bless `0.2.6` and advertises as `SprayShark`. BLE is
the default control mode; `--mode terminal` selects the separate text-command
interface instead.

## GATT service

The Pi exposes a Nordic UART Service (NUS)-compatible GATT service:

| Attribute | UUID | Properties | Purpose |
|---|---|---|---|
| Service | `6E400001-B5A3-F393-E0A9-E50E24DCCA9E` | — | Service containing the characteristics below |
| RX characteristic | `6E400002-B5A3-F393-E0A9-E50E24DCCA9E` | Write, write without response | Receives Dabble Gamepad packets |
| TX characteristic | `6E400003-B5A3-F393-E0A9-E50E24DCCA9E` | Notify | Present for BLE connection/subscription status; no robot command data is sent on it |

The RX characteristic is writable. The application installs its
`write_request_func` before starting the Bless server. A write is passed to the
Dabble packet decoder; it is not interpreted as a serial command directly.

When advertising starts, the application prints
`Advertising over BLE as SprayShark`. It prints `Connected over BLE` when it
receives a first write or when Bless reports a connected/subscribed client.

## Dabble packet format

The application accepts exactly one eight-byte Gamepad packet per
characteristic write:

```text
Byte:    0  1  2  3  4  5        6        7
Value:  FF 01 01 01 02 ACTION   DPAD     00
```

Bytes 0–4 are the fixed prefix `FF 01 01 01 02`; byte 5 is the action-button
bitmask; byte 6 is the D-pad bitmask; byte 7 must be `00`. A different length,
prefix, or final byte is malformed. The final-byte requirement follows the
packet format currently used by the decoder and should be confirmed against a
live Dabble session.

Each button is an independent bit. A bit is set while the corresponding button
is held; multiple set bits represent simultaneous holds.

### Action buttons (byte 5)

| Button | Mask |
|---|---:|
| Start | `0x01` |
| Select | `0x02` |
| Triangle | `0x04` |
| Circle | `0x08` |
| X / Cross | `0x10` |
| Square | `0x20` |

### D-pad buttons (byte 6)

| Button | Mask | Current robot action |
|---|---:|---|
| Up | `0x01` | Drive forward |
| Down | `0x02` | Drive backward |
| Left | `0x04` | Turn actuator left |
| Right | `0x08` | Turn actuator right |

Pressing Triangle toggles the pump state once per press (a held Triangle does
not repeatedly toggle it). Releasing Triangle does not change the pump state;
press it again to toggle the pump off. The Pi requests the state through the
ESP32 serial interface and prints the ESP32's confirmation after a successful
toggle. This confirms the command response, not the physical relay or pump
state. BLE disconnect, malformed input, and application shutdown request the
pump to turn off.

## Input-to-control behavior

The Pi evaluates the D-pad bits independently by axis. One vertical direction
can control drive while one horizontal direction controls the actuator in the
same packet. For example, Up + Left requests forward drive and left actuator
movement concurrently.

| D-pad state | Drive request | Actuator request |
|---|---|---|
| Up | `FORWARD` | `STOP` |
| Down | `BACKWARD` | `STOP` |
| Left | `STOP` | `LEFT` |
| Right | `STOP` | `RIGHT` |
| Up + Left | `FORWARD` | `LEFT` |
| Up + Right | `FORWARD` | `RIGHT` |
| Down + Left | `BACKWARD` | `LEFT` |
| Down + Right | `BACKWARD` | `RIGHT` |

A packet with both button bytes set to zero releases all controls. A malformed
packet also queues a stopped state. The Pi controller sends existing ESP32
serial commands; see [`pi_esp32_serial.md`](pi_esp32_serial.md) for command
names and the behavior required when stopping only one axis.

The axes are evaluated independently: no Up/Down button means drive `STOP`;
simultaneous Up + Down also means drive `STOP`. No Left/Right button means
actuator `STOP`; simultaneous Left + Right also means actuator `STOP`. A
conflict or release on one axis does not cancel a valid direction on the other
axis.

## Timing and failure behavior

- The Pi checks BLE connection state every 500 ms.
- If Bless reports a connected/subscribed client, the Pi sends `PING` to the
  ESP32 every 500 ms so the ESP32's independent command timeout is refreshed.
- If a previously reported connection becomes disconnected, the Pi requests
  `STOP` for both controls and turns the pump off.
- If no client is reported as connected/subscribed, absence of a valid Dabble
  packet for one second causes the Pi to stop any active controls and turn the
  pump off.
- On application shutdown, the Pi stops the BLE server, requests both controls
  to stop, and turns the pump off.

Bless connection reporting may depend on subscription to the TX notification
characteristic. The first-write message and one-second input fallback help
when no subscription is reported. **Current limitation:** when Bless reports
a subscribed connection, the Pi continues sending heartbeat pings even if
Dabble packets stop arriving. Thus the one-second stale-input fallback does
not apply in that state; an enabled pump can remain on until a Triangle press,
BLE disconnect, application shutdown, or ESP32 command timeout after Pi-to-ESP32
traffic stops. This behavior has not been validated with a live Dabble
connection and should be considered during hardware testing.

## Implementation and verification

- BLE server, packet validation, button decoding, heartbeat, and stop handling:
  `firmware/rpi/components/bluetooth.py`
- Mode selection and application lifecycle: `firmware/rpi/main.py`
- Control-state coordination: `firmware/rpi/robot_controller.py`
- Automated coverage: `firmware/rpi/tests/test_bluetooth.py`

Automated tests use a mocked Bless server and verify application callback and
control logic; they do not prove compatibility with the real Bless/BlueZ
stack, a Dabble app, or robot hardware. Confirm BLE writes, connection
reporting, releases, simultaneous controls, and disconnect behavior on the
target Raspberry Pi before relying on them.
