# Dabble GamePad BLE Interface

## 1. Purpose and Topology

The Dabble GamePad app runs on a phone and connects to the Raspberry Pi over
Bluetooth Low Energy (BLE). The Pi is the BLE peripheral and translates
GamePad directions into the USB serial commands documented in
[pi_esp32_serial.md](pi_esp32_serial.md). The ESP32 does not communicate with
Dabble or BLE directly.

## 2. BLE GATT Service

The Pi advertises as `SprayShark` and exposes a UART-style GATT service:

| Attribute | UUID | Role |
|---|---|---|
| UART service | `6E400001-B5A3-F393-E0A9-E50E24DCCA9E` | Groups the UART characteristics |
| RX characteristic | `6E400002-B5A3-F393-E0A9-E50E24DCCA9E` | Phone writes Dabble bytes to the Pi |
| TX characteristic | `6E400003-B5A3-F393-E0A9-E50E24DCCA9E` | Notification characteristic; current Pi code does not publish payloads |

Use the Dabble app to connect to the advertised `SprayShark` peripheral and
write its GamePad data to the RX characteristic. The Pi prints
`Advertising over BLE` after advertising starts. It prints `Connected over BLE`
when the client subscribes to TX notifications or sends its first RX write.

## 3. Dabble Frame Format

The custom parser accepts Dabble frames with a start byte, module and function
IDs, a length-prefixed argument list, and an end byte:

```text
FF [module_id] [function_id] [argument_count]
   ([argument_length] [argument_bytes])... 00
```

The supported digital GamePad frame contains one two-byte argument:

```text
FF 01 01 01 02 [ACTION_BUTTONS] [DPAD_BUTTONS] 00
```

Offsets are zero-based: the action byte is at offset 5 and the D-pad byte is
at offset 6. The action byte is parsed but is not used to control the robot.

BLE writes are fed to a stream parser. It handles fragmented frames and
multiple concatenated frames in the receive buffer.

### Action byte (offset 5)

| Button | Mask |
|---|---:|
| Start | `0x01` |
| Select | `0x02` |
| Triangle | `0x04` |
| Circle | `0x08` |
| Cross (X) | `0x10` |
| Square | `0x20` |

### D-pad byte (offset 6)

| Button | Mask | Pi-to-ESP32 command |
|---|---:|---|
| Up | `0x01` | `FORWARD` |
| Down | `0x02` | `BACKWARD` |
| Left | `0x04` | `LEFT` (actuator) |
| Right | `0x08` | `RIGHT` (actuator) |

Exactly one supported direction is required. No direction, multiple directions,
or unsupported high bits result in `STOP`. Unsupported Dabble modules are
ignored. A GamePad frame with an unsupported function or argument shape also
sets the direction to `STOP`.

## 4. Hold, Release, and Stop Behavior

A valid digital GamePad frame updates the current direction. That direction
remains active until another valid GamePad frame changes it; a D-pad byte of
`0x00` releases the buttons and results in `STOP`. There is no two-second
software hold limit. While a direction remains active, the Pi resends its
command every 500 ms to keep the ESP32 command watchdog alive.

When the Pi detects that its BLE connection state has ended, it resets the
input state and dispatches `STOP`. In the current Bless integration, connection
state is established by a TX notification subscription or an RX write, and a
TX unsubscribe resets the input. If the client writes RX without subscribing
to TX and then disconnects unexpectedly, the implementation does not have a
reliable explicit disconnect event to clear a latched direction. This case
requires physical BLE verification and should not be treated as a verified
disconnect safety mechanism.

The Pi does not read actuator limit-switch signals. Actuator end-stop behavior
is handled by the actuator's internal limit switches.

## 5. Implementation References

- BLE peripheral and Dabble parser: `firmware/rpi/components/bluetooth.py`
- Direction dispatch and 500 ms refresh: `firmware/rpi/main.py`
- Pi-to-ESP32 serial contract: [pi_esp32_serial.md](pi_esp32_serial.md)
