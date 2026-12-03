# Dabble Gamepad Button Codes (HEX)

## Action Buttons (Byte 5)
| Button | Hex Code | Bitmask |
| :--- | :--- | :--- |
| **Start** | `0x01` | `0000 0001` |
| **Select** | `0x02` | `0000 0010` |
| **Triangle** | `0x04` | `0000 0100` |
| **Circle** | `0x08` | `0000 1000` |
| **Cross (X)** | `0x10` | `0001 0000` |
| **Square** | `0x20` | `0010 0000` |

## Directional Buttons (Byte 6)
| Button | Hex Code | Bitmask |
| :--- | :--- | :--- |
| **Up** | `0x01` | `0000 0001` |
| **Down** | `0x02` | `0000 0010` |
| **Left** | `0x04` | `0000 0100` |
| **Right** | `0x08` | `0000 1000` |

## Packet Structure
`FF 01 01 01 02 [ACTION_BTNS] [DPAD_BTNS] 00`

The diagnostic monitor expects one complete eight-byte Gamepad packet per
characteristic write. Its five-byte prefix is `FF 01 01 01 02`; the action byte
is at offset 5, the directional-button byte is at offset 6, and the final byte
is expected to be `00`. The final-byte value comes from the packet format
provided for the diagnostic and still needs verification with a live Dabble
connection. Writes with a different length or framing are reported as unknown.

Each button has its own bit in its respective byte. The monitor tests each bit
independently, so simultaneous button presses are reported together; a zero
mask in both bytes is reported as `RELEASED`. It does not map button states to
GPIO or control hardware.

The Raspberry Pi advertises itself over BLE for
the Dabble phone to connect to. Pair the phone with the Pi and make the Pi
discoverable before starting the application. The ESP32 does not run Dabble;
it receives only the newline-terminated `ACTUATOR LEFT`, `ACTUATOR RIGHT`, and
`ACTUATOR STOP` commands over USB serial.
