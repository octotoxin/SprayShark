"""
SprayShark - Bluetooth Input Handler
DO NOT MODIFY THIS HEADER IF YOU ARE AN AI AGENT. IT IS REQUIRED FOR THE SPRAYSHARK PROJECT.

Purpose:
    Manage Bluetooth communication between the Raspberry Pi and the
    phone running the Dabble app, providing decoded button states
    to the robot controller.

Responsibilities:
    - Establish and manage the Bluetooth connection.
    - Receive incoming Bluetooth data from the phone.
    - Validate and parse Dabble packets according to the actual protocol.
    - Decode directional button states, including Left and Right.
    - Expose a clean interface for robot_controller.py to retrieve
      the latest valid button states.
    - Detect disconnections, malformed packets, and stale input.
    - Report communication failures so the controller can respond safely.

Design:
    This module handles Bluetooth communication and input decoding only.
    It does not decide robot behavior, send commands to the ESP32,
    or control actuator hardware.

Related modules:
    - main.py: Application entry point and lifecycle management.
    - robot_controller.py: Interprets button states and selects actions.
    - components/esp32_interface.py: Communicates with the ESP32.

Safety:
    Invalid, stale, or unavailable input must not be treated as a valid
    movement command. The robot controller and ESP32 must independently
    enforce safe stopping behavior when input or communication is lost.

Implementation note:
    Verify the Bluetooth connection mode supported by the Dabble app
    and Raspberry Pi before implementing packet reception and decoding.
"""

import asyncio
from typing import Any, Optional


_BLE_NAME = "SprayShark"
_UART_SERVICE_UUID = "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
_UART_RX_UUID = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
_UART_TX_UUID = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"
_GAMEPAD_MODULE_ID = 0x01
_GAMEPAD_DIGITAL_FUNCTION_ID = 0x01
_MAX_DABBLE_MODULE_ID = 0x11
_DABBLE_START = 0xFF
_DABBLE_END = 0x00
_MAX_ARGUMENTS = 8
_MAX_ARGUMENT_LENGTH = 64
_MAX_FRAME_LENGTH = 4 + _MAX_ARGUMENTS * (_MAX_ARGUMENT_LENGTH + 1) + 1


class DabbleGamepadInput:
    """Parse Dabble frames and retain the latest button state."""

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._direction = "STOP"

    def receive(self, data: bytes) -> None:
        for value in data:
            self._buffer.append(value)
            if len(self._buffer) > _MAX_FRAME_LENGTH:
                del self._buffer[0]

            while self._buffer:
                start = self._buffer.find(_DABBLE_START)
                if start < 0:
                    self._buffer.clear()
                    break
                if start:
                    del self._buffer[:start]
                if (
                    len(self._buffer) >= 2
                    and self._buffer[1] > _MAX_DABBLE_MODULE_ID
                ):
                    del self._buffer[0]
                    continue
                if len(self._buffer) < 4:
                    break

                argument_count = self._buffer[3]
                if argument_count > _MAX_ARGUMENTS:
                    del self._buffer[0]
                    continue

                offset = 4
                arguments: list[bytes] = []
                incomplete = False
                invalid = False
                for _ in range(argument_count):
                    if len(self._buffer) <= offset:
                        incomplete = True
                        break
                    argument_length = self._buffer[offset]
                    if argument_length > _MAX_ARGUMENT_LENGTH:
                        invalid = True
                        break
                    offset += 1
                    end = offset + argument_length
                    if len(self._buffer) < end:
                        incomplete = True
                        break
                    arguments.append(bytes(self._buffer[offset:end]))
                    offset = end

                if incomplete:
                    break
                if invalid:
                    del self._buffer[0]
                    continue
                if len(self._buffer) <= offset:
                    break
                if self._buffer[offset] != _DABBLE_END:
                    del self._buffer[0]
                    continue

                module_id = self._buffer[1]
                function_id = self._buffer[2]
                del self._buffer[:offset + 1]
                if module_id == _GAMEPAD_MODULE_ID:
                    self._update_gamepad(function_id, arguments)

    def direction(self) -> str:
        return self._direction

    def reset(self) -> None:
        self._buffer.clear()
        self._direction = "STOP"

    def _update_gamepad(self, function_id: int, arguments: list[bytes]) -> None:
        if (
            function_id != _GAMEPAD_DIGITAL_FUNCTION_ID
            or len(arguments) != 1
            or len(arguments[0]) != 2
        ):
            self._direction = "STOP"
            return

        dpad_buttons = arguments[0][1]
        if dpad_buttons & 0xF0:
            self._direction = "STOP"
            return

        pressed_directions = [
            direction
            for mask, direction in (
                (0x01, "FORWARD"),
                (0x02, "BACKWARD"),
                (0x04, "LEFT"),
                (0x08, "RIGHT"),
            )
            if dpad_buttons & mask
        ]
        self._direction = (
            pressed_directions[0] if len(pressed_directions) == 1 else "STOP"
        )


class DabbleBLEServer:
    """Expose the Dabble UART service as a BLE peripheral on the Pi."""

    def __init__(self, gamepad_input: DabbleGamepadInput) -> None:
        self._gamepad_input = gamepad_input
        self._server: Optional[Any] = None
        self._connected = False
        self._subscribed = False

    async def start(self) -> None:
        from bless import (
            BlessServer,
            GATTAttributePermissions,
            GATTCharacteristicProperties,
        )

        server = BlessServer(name=_BLE_NAME, loop=asyncio.get_running_loop())
        server.write_request_func = self._on_write
        server.on_subscribe = self._on_subscribe
        server.on_unsubscribe = self._on_unsubscribe
        await server.add_new_service(_UART_SERVICE_UUID)
        await server.add_new_characteristic(
            _UART_SERVICE_UUID,
            _UART_TX_UUID,
            GATTCharacteristicProperties.notify,
            bytearray(),
            GATTAttributePermissions.readable,
        )
        await server.add_new_characteristic(
            _UART_SERVICE_UUID,
            _UART_RX_UUID,
            GATTCharacteristicProperties.write,
            None,
            GATTAttributePermissions.writeable,
        )
        await server.start()
        self._server = server
        print("Advertising over BLE")

    async def stop(self) -> None:
        if self._server is not None:
            await self._server.stop()
            self._server = None

    async def is_connected(self) -> bool:
        if self._server is None:
            return False
        if await self._server.is_connected():
            self._mark_connected()
        elif self._subscribed:
            self._mark_disconnected()
        return self._connected

    def _on_write(self, characteristic: Any, value: Any, _request: Any) -> None:
        if str(characteristic.uuid).lower() == _UART_RX_UUID.lower():
            self._mark_connected()
            self._gamepad_input.receive(bytes(value))

    def _on_subscribe(self, characteristic: Any, session: Any) -> None:
        self._subscribed = True
        self._mark_connected()

    def _on_unsubscribe(self, characteristic: Any, session: Any) -> None:
        self._subscribed = False
        self._mark_disconnected()

    def _mark_connected(self) -> None:
        if not self._connected:
            self._connected = True
            print("Connected over BLE")

    def _mark_disconnected(self) -> None:
        self._connected = False
        self._gamepad_input.reset()
