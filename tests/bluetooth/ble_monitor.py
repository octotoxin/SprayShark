import asyncio
from typing import Any

from bless import (
    BlessServer,
    GATTAttributePermissions,
    GATTCharacteristicProperties,
)
from bless.backends.characteristic import BlessGATTCharacteristic

DEVICE_NAME = "SprayShark"
NUS_SERVICE_UUID = "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
NUS_RX_CHARACTERISTIC_UUID = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
NUS_TX_CHARACTERISTIC_UUID = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"


def print_received(value: Any) -> None:
    hex_bytes = " ".join(f"{byte:02X}" for byte in value)
    ascii_bytes = "".join(
        chr(byte) if 32 <= byte <= 126 else "." for byte in value
    )
    print(f"Received: {hex_bytes} | ASCII: {ascii_bytes}")


def handle_write(characteristic, value: bytes, request) -> None:
    print_received(value)


def handle_write_request(
    characteristic: BlessGATTCharacteristic, value: Any, **kwargs: Any
) -> None:
    print_received(value)


def handle_subscribe(characteristic, session) -> None:
    print("Connected over BLE")


async def main() -> None:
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
