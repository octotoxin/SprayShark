import asyncio
import sys
import types
from enum import Flag, auto

import pytest

from firmware.rpi.components import bluetooth
from firmware.rpi.components.bluetooth import (
    controls_from_buttons,
    decode_dabble_packet,
)
from firmware.rpi.robot_controller import RobotController


def packet(action: int, dpad: int) -> bytes:
    return bytes((0xFF, 0x01, 0x01, 0x01, 0x02, action, dpad, 0x00))


@pytest.mark.parametrize(
    ("dpad", "expected"),
    [
        (0x05, ("FORWARD", "LEFT")),
        (0x09, ("FORWARD", "RIGHT")),
        (0x06, ("BACKWARD", "LEFT")),
        (0x0A, ("BACKWARD", "RIGHT")),
        (0x00, ("STOP", "STOP")),
    ],
)
def test_decodes_combined_dpad_button_states(dpad, expected) -> None:
    active_buttons = decode_dabble_packet(packet(action=0x10, dpad=dpad))

    assert active_buttons is not None
    assert "X" in active_buttons
    assert controls_from_buttons(active_buttons) == expected


@pytest.mark.parametrize(
    "raw",
    [
        b"\xFF\x01\x01",
        b"\x00\x01\x01\x01\x02\x00\x01\x00",
        b"\xFF\x01\x01\x01\x02\x00\x01\x01",
    ],
)
def test_rejects_malformed_dabble_packets(raw: bytes) -> None:
    assert decode_dabble_packet(raw) is None


class FakeESP32:
    def __init__(self) -> None:
        self.commands = []

    def ping(self) -> None:
        self.commands.append(("PING",))

    def set_movement(self, direction: str) -> str:
        self.commands.append(("movement", direction))
        return direction

    def set_actuator(self, direction: str) -> str:
        self.commands.append(("actuator", direction))
        return direction

    def set_pump(self, enabled: bool) -> str:
        self.commands.append(("pump", enabled))
        return "PUMP_ON" if enabled else "PUMP_OFF"


def test_simultaneous_controls_use_existing_serial_commands() -> None:
    esp32 = FakeESP32()
    controller = RobotController(esp32)

    controller.set_controls("FORWARD", "LEFT")

    assert esp32.commands == [
        ("movement", "FORWARD"),
        ("actuator", "LEFT"),
    ]


def test_releasing_one_axis_stops_then_reapplies_the_held_axis() -> None:
    esp32 = FakeESP32()
    controller = RobotController(esp32)
    controller.set_controls("FORWARD", "LEFT")
    esp32.commands.clear()

    controller.set_controls("STOP", "LEFT")

    assert esp32.commands == [
        ("movement", "STOP"),
        ("actuator", "LEFT"),
    ]


def test_conflicting_directions_stop_the_conflicted_axis() -> None:
    active_buttons = decode_dabble_packet(packet(action=0, dpad=0x0F))

    assert active_buttons is not None
    assert controls_from_buttons(active_buttons) == ("STOP", "STOP")


def test_invalid_control_state_does_not_send_commands() -> None:
    esp32 = FakeESP32()
    controller = RobotController(esp32)

    with pytest.raises(ValueError, match="Unsupported movement"):
        controller.set_controls("LEFT", "STOP")
    assert esp32.commands == []


def test_triangle_press_toggles_pump_once_and_disconnect_stops_it(
    monkeypatch, capsys
) -> None:
    class Properties(Flag):
        write = auto()
        write_without_response = auto()
        notify = auto()

    class Permissions(Flag):
        readable = auto()
        writeable = auto()

    class FakeBlessServer:
        instance = None

        def __init__(self, name: str) -> None:
            self.name = name
            self.started = False
            self.stopped = False
            self.connection_states = [True, False]
            FakeBlessServer.instance = self

        async def add_gatt(self, gatt) -> None:
            self.gatt = gatt

        async def start(self) -> bool:
            assert callable(self.write_request_func)
            self.started = True
            return True

        async def is_connected(self) -> bool:
            if self.connection_states:
                return self.connection_states.pop(0)
            return False

        async def stop(self) -> bool:
            self.stopped = True
            return True

    bless_module = types.ModuleType("bless")
    bless_module.__path__ = []
    bless_module.BlessServer = FakeBlessServer
    bless_module.GATTAttributePermissions = Permissions
    bless_module.GATTCharacteristicProperties = Properties
    backends_module = types.ModuleType("bless.backends")
    backends_module.__path__ = []
    characteristic_module = types.ModuleType("bless.backends.characteristic")
    characteristic_module.BlessGATTCharacteristic = type(
        "BlessGATTCharacteristic", (), {}
    )
    monkeypatch.setitem(sys.modules, "bless", bless_module)
    monkeypatch.setitem(sys.modules, "bless.backends", backends_module)
    monkeypatch.setitem(
        sys.modules, "bless.backends.characteristic", characteristic_module
    )
    monkeypatch.setattr(bluetooth, "HEARTBEAT_INTERVAL_SECONDS", 0.01)

    class FakeController:
        def __init__(self) -> None:
            self.states = []
            self.pump_states = []
            self.applied = asyncio.Event()

        def set_controls(self, movement: str, actuator: str) -> None:
            self.states.append((movement, actuator))
            self.applied.set()

        def set_pump(self, enabled: bool) -> str:
            self.pump_states.append(enabled)
            return "PUMP_ON" if enabled else "PUMP_OFF"

    async def exercise_server() -> None:
        controller = FakeController()
        esp32 = FakeESP32()
        task = asyncio.create_task(bluetooth.run_ble_control(controller, esp32))
        while FakeBlessServer.instance is None or not FakeBlessServer.instance.started:
            await asyncio.sleep(0)

        server = FakeBlessServer.instance
        server.write_request_func(None, packet(action=0x04, dpad=0x05))
        server.write_request_func(None, packet(action=0x04, dpad=0x05))
        server.write_request_func(None, packet(action=0, dpad=0))
        server.write_request_func(None, packet(action=0x04, dpad=0))
        server.write_request_func(None, packet(action=0, dpad=0))
        server.write_request_func(None, packet(action=0x04, dpad=0))
        await asyncio.wait_for(controller.applied.wait(), timeout=1.0)
        assert server.name == "SprayShark"
        assert controller.states[0] == ("FORWARD", "LEFT")

        deadline = asyncio.get_running_loop().time() + 1.0
        while (
            ("STOP", "STOP") not in controller.states
            or controller.pump_states != [True, False, True, False]
        ):
            if asyncio.get_running_loop().time() >= deadline:
                raise AssertionError(
                    "Triangle toggle or BLE disconnect pump shutdown failed"
                )
            await asyncio.sleep(0.001)
        assert controller.pump_states == [True, False, True, False]
        pump_output = capsys.readouterr().out
        assert pump_output.count("ESP32 confirmed spray pump state: PUMP_ON") == 2
        assert pump_output.count("ESP32 confirmed spray pump state: PUMP_OFF") == 1
        assert esp32.commands[0] == ("PING",)

        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert server.stopped

    asyncio.run(exercise_server())
