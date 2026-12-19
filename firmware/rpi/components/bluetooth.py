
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
from typing import TYPE_CHECKING, Any, Optional, Set, Tuple

ControlState = Tuple[str, str]
STOPPED_STATE: ControlState = ("STOP", "STOP")
HEARTBEAT_INTERVAL_SECONDS = 0.5
INPUT_TIMEOUT_SECONDS = 1.0
STOP_WORKER = object()
INVALID_PACKET = object()

DABBLE_PREFIX = b"\xFF\x01\x01\x01\x02"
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

if TYPE_CHECKING:
    if __package__ and "." in __package__:
        from ..robot_controller import RobotController
        from .esp32_interface import ESP32Interface
    else:
        from robot_controller import RobotController
        from components.esp32_interface import ESP32Interface


def decode_dabble_packet(packet: bytes) -> Optional[Set[str]]:
    """Return all held Dabble buttons, or None for a malformed packet."""
    if len(packet) != 8 or packet[:5] != DABBLE_PREFIX or packet[7] != 0:
        return None

    action_mask = packet[5]
    dpad_mask = packet[6]
    active_buttons = {
        name for mask, name in ACTION_BUTTONS.items() if action_mask & mask
    }
    active_buttons.update(
        name for mask, name in DPAD_BUTTONS.items() if dpad_mask & mask
    )
    return active_buttons


def controls_from_buttons(active_buttons: Set[str]) -> ControlState:
    """Map D-pad states to independent drive and actuator commands."""
    movement_bits = {"UP", "DOWN"} & active_buttons
    if movement_bits == {"UP"}:
        movement = "FORWARD"
    elif movement_bits == {"DOWN"}:
        movement = "BACKWARD"
    else:
        movement = "STOP"

    actuator_bits = {"LEFT", "RIGHT"} & active_buttons
    if actuator_bits == {"LEFT"}:
        actuator = "LEFT"
    elif actuator_bits == {"RIGHT"}:
        actuator = "RIGHT"
    else:
        actuator = "STOP"

    return movement, actuator


async def run_ble_control(
    controller: "RobotController", esp32: "ESP32Interface"
) -> None:
    """Advertise a NUS-compatible GATT service and apply Dabble button states."""
    from bless import (
        BlessServer,
        GATTAttributePermissions,
        GATTCharacteristicProperties,
    )
    from bless.backends.characteristic import BlessGATTCharacteristic

    service_uuid = "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
    rx_uuid = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
    tx_uuid = "6E400003-B5A3-F393-E0A9-E50E24DCCA9E"
    server = BlessServer(name="SprayShark")
    state_queue: asyncio.Queue[Any] = asyncio.Queue()
    loop = asyncio.get_running_loop()
    last_packet_time: Optional[float] = None
    connection_announced = False

    def announce_connection() -> None:
        nonlocal connection_announced
        if not connection_announced:
            print("Connected over BLE")
            connection_announced = True

    def handle_write(
        characteristic: BlessGATTCharacteristic,
        value: Any,
        **kwargs: Any,
    ) -> None:
        nonlocal last_packet_time
        announce_connection()
        active_buttons = decode_dabble_packet(bytes(value))
        if active_buttons is None:
            print("Malformed Dabble packet; stopping robot controls.")
            state_queue.put_nowait(INVALID_PACKET)
            return

        last_packet_time = loop.time()
        print(
            "Dabble buttons: "
            + (", ".join(sorted(active_buttons)) if active_buttons else "RELEASED")
        )
        state_queue.put_nowait(active_buttons)

    await server.add_gatt(
        {
            service_uuid: {
                rx_uuid: {
                    "Properties": (
                        GATTCharacteristicProperties.write
                        | GATTCharacteristicProperties.write_without_response
                    ),
                    "Permissions": GATTAttributePermissions.writeable,
                    "Value": None,
                },
                tx_uuid: {
                    "Properties": GATTCharacteristicProperties.notify,
                    "Permissions": GATTAttributePermissions.readable,
                    "Value": bytearray(),
                },
            }
        }
    )

    server.write_request_func = handle_write
    if not await server.start():
        raise RuntimeError("BLE advertising could not be started")

    print("Advertising over BLE as SprayShark")

    async def process_commands() -> None:
        nonlocal connection_announced
        next_heartbeat = loop.time() + HEARTBEAT_INTERVAL_SECONDS
        was_connected = False
        current_state = STOPPED_STATE
        current_buttons: Set[str] = set()
        pump_enabled = False

        def stop_pump() -> None:
            nonlocal pump_enabled
            if pump_enabled:
                controller.set_pump(False)
                pump_enabled = False

        while True:
            timeout = max(0.0, next_heartbeat - loop.time())
            try:
                item = await asyncio.wait_for(
                    state_queue.get(), timeout=timeout
                )
            except asyncio.TimeoutError:
                item = None

            if item is STOP_WORKER:
                return

            if item is INVALID_PACKET:
                controller.set_controls(*STOPPED_STATE)
                current_state = STOPPED_STATE
                stop_pump()
                current_buttons = {"TRIANGLE"}
            elif item is not None:
                active_buttons = item
                state = (
                    controls_from_buttons(active_buttons)
                    if active_buttons
                    else STOPPED_STATE
                )
                controller.set_controls(*state)
                current_state = state
                if (
                    "TRIANGLE" in active_buttons
                    and "TRIANGLE" not in current_buttons
                ):
                    next_pump_state = not pump_enabled
                    response = controller.set_pump(next_pump_state)
                    pump_enabled = next_pump_state
                    print(f"ESP32 confirmed spray pump state: {response}")
                current_buttons = active_buttons

            if loop.time() >= next_heartbeat:
                connected = await server.is_connected()
                now = loop.time()
                if connected:
                    announce_connection()
                    esp32.ping()
                elif was_connected:
                    controller.set_controls(*STOPPED_STATE)
                    current_state = STOPPED_STATE
                    stop_pump()
                    current_buttons = {"TRIANGLE"}
                    connection_announced = False
                    print("BLE connection lost; robot controls stopped.")
                elif (
                    last_packet_time is None
                    or now - last_packet_time >= INPUT_TIMEOUT_SECONDS
                ):
                    if current_state != STOPPED_STATE:
                        controller.set_controls(*STOPPED_STATE)
                        print("Dabble input timed out; robot controls stopped.")
                    current_state = STOPPED_STATE
                    stop_pump()
                    current_buttons = {"TRIANGLE"}
                    connection_announced = False
                elif (
                    last_packet_time is not None
                    and now - last_packet_time < INPUT_TIMEOUT_SECONDS
                ):
                    esp32.ping()
                was_connected = connected
                next_heartbeat = now + HEARTBEAT_INTERVAL_SECONDS

    worker = asyncio.create_task(process_commands())
    forever = asyncio.get_running_loop().create_future()
    try:
        done, _ = await asyncio.wait(
            (worker, forever), return_when=asyncio.FIRST_COMPLETED
        )
        if worker in done:
            await worker
    finally:
        if not worker.done():
            while not state_queue.empty():
                state_queue.get_nowait()
            state_queue.put_nowait(set())
            state_queue.put_nowait(STOP_WORKER)
            await worker
        try:
            if not await server.stop():
                raise RuntimeError("BLE server could not be stopped")
        finally:
            controller.set_controls(*STOPPED_STATE)
            controller.set_pump(False)
