from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

DEVICE_NAME = "SprayShark"
NUS_SERVICE_UUID = "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
NUS_RX_CHARACTERISTIC_UUID = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
NUS_TX_CHARACTERISTIC_UUID = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"

if TYPE_CHECKING:
    from bless.backends.characteristic import BlessGATTCharacteristic

ACTION_BUTTONS = {
    0x01: "START",
    0x02: "SELECT",
    0x04: "TRIANGLE",
    0x08: "CIRCLE",
    0x10: "X",
    0x20: "SQUARE",
}

DPAD_BUTTONS = {
    0x01: "UP",
    0x02: "DOWN",
    0x04: "LEFT",
    0x08: "RIGHT",
}


def decode_dabble_packet(raw: bytes) -> str | None:
    if (
        len(raw) != 8
        or raw[:5] != b"\xFF\x01\x01\x01\x02"
        or raw[7] != 0
    ):
        return None

    action_mask = raw[5]
    dpad_mask = raw[6]
    pressed = [
        name for mask, name in DPAD_BUTTONS.items() if dpad_mask & mask
    ]
    pressed.extend(
        name for mask, name in ACTION_BUTTONS.items() if action_mask & mask
    )
    return " + ".join(pressed) if pressed else "RELEASED"


def print_received(value: Any) -> None:
    raw = bytes(value)
    hex_bytes = " ".join(f"{byte:02X}" for byte in raw)
    ascii_bytes = "".join(
        chr(byte) if 32 <= byte <= 126 else "." for byte in raw
    )
    button_state = decode_dabble_packet(raw)
    if button_state is None:
        button_state = "UNKNOWN FRAME"
    print(f"Received: {hex_bytes} | ASCII: {ascii_bytes} | Buttons: {button_state}")


def handle_write_request(
    characteristic: BlessGATTCharacteristic, value: Any, **kwargs: Any
) -> None:
    print_received(value)


def handle_write(
    characteristic: BlessGATTCharacteristic, value: Any, request: Any
) -> None:
    print_received(value)


def handle_subscribe(characteristic, session) -> None:
    print("Connected over BLE")


async def main() -> None:
    from bless import (
        BlessServer,
        GATTAttributePermissions,
        GATTCharacteristicProperties,
    )

    server = BlessServer(name=DEVICE_NAME)
    await server.add_gatt(
        {
            NUS_SERVICE_UUID: {
                NUS_RX_CHARACTERISTIC_UUID: {
                    "Properties": (
                        GATTCharacteristicProperties.write
                        | GATTCharacteristicProperties.write_without_response
                    ),
                    "Permissions": GATTAttributePermissions.writeable,
                    "Value": None,
                    "OnWrite": handle_write,
                },
                NUS_TX_CHARACTERISTIC_UUID: {
                    "Properties": GATTCharacteristicProperties.notify,
                    "Permissions": GATTAttributePermissions.readable,
                    "Value": bytearray(),
                    "OnSubscribe": handle_subscribe,
                },
            }
        }
    )

    server.write_request_func = handle_write_request
    started = await server.start()
    if not started:
        raise RuntimeError("BLE advertising could not be started")

    print("Advertising over BLE as SprayShark")
    try:
        await asyncio.Event().wait()
    finally:
        await server.stop()


if __name__ == "__main__":
    asyncio.run(main())
