import asyncio
import sys
import time
from types import ModuleType, SimpleNamespace

import pytest

import firmware.rpi.main as rpi_main
from firmware.rpi.components.bluetooth import DabbleBLEServer, DabbleGamepadInput
from firmware.rpi.main import (
    _direction_command_due,
    _dispatch_dabble_direction,
)


def gamepad_frame(dpad_buttons: int) -> bytes:
    return bytes((0xFF, 0x01, 0x01, 0x01, 0x02, 0x00, dpad_buttons, 0x00))


def test_gamepad_parser_handles_partial_and_concatenated_frames() -> None:
    gamepad = DabbleGamepadInput()

    gamepad.receive(gamepad_frame(0x04)[:3])
    assert gamepad.direction() == "STOP"

    gamepad.receive(gamepad_frame(0x04)[3:] + gamepad_frame(0x08))
    assert gamepad.direction() == "RIGHT"


def test_gamepad_maps_dpad_and_ambiguous_buttons_to_safe_states() -> None:
    gamepad = DabbleGamepadInput()
    for dpad_buttons, expected in (
        (0x00, "STOP"),
        (0x01, "FORWARD"),
        (0x02, "BACKWARD"),
        (0x04, "LEFT"),
        (0x08, "RIGHT"),
        (0x05, "STOP"),
        (0x0C, "STOP"),
        (0x10, "STOP"),
    ):
        gamepad.receive(gamepad_frame(dpad_buttons))
        assert gamepad.direction() == expected


def test_held_direction_does_not_expire_without_a_release_frame() -> None:
    gamepad = DabbleGamepadInput()

    gamepad.receive(gamepad_frame(0x04))
    time.sleep(2.1)

    assert gamepad.direction() == "LEFT"


def test_reset_after_disconnect_requires_a_new_button_frame() -> None:
    gamepad = DabbleGamepadInput()
    gamepad.receive(gamepad_frame(0x08))

    gamepad.reset()

    assert gamepad.direction() == "STOP"


def test_gamepad_parser_resynchronizes_after_invalid_frame() -> None:
    gamepad = DabbleGamepadInput()

    gamepad.receive(b"\xFF\x01\x01\xFF" + gamepad_frame(0x04))

    assert gamepad.direction() == "LEFT"


def test_held_direction_is_refreshed_but_stop_is_not_repeated() -> None:
    assert _direction_command_due("LEFT", "STOP", 0.0, 0.0)
    assert not _direction_command_due("LEFT", "LEFT", 0.0, 0.49)
    assert _direction_command_due("LEFT", "LEFT", 0.0, 0.5)
    assert _direction_command_due("FORWARD", "FORWARD", 0.0, 0.5)
    assert _direction_command_due("RIGHT", "LEFT", 0.5, 0.6)
    assert _direction_command_due("STOP", "RIGHT", 0.6, 0.7)
    assert not _direction_command_due("STOP", "STOP", 0.0, 10.0)


def test_dabble_direction_dispatches_to_motors_or_actuator() -> None:
    class FakeController:
        def __init__(self) -> None:
            self.commands = []

        def set_actuator(self, direction: str) -> None:
            self.commands.append(("actuator", direction))

        def set_movement(self, direction: str) -> None:
            self.commands.append(("movement", direction))

    controller = FakeController()
    _dispatch_dabble_direction(controller, "FORWARD", "STOP")
    _dispatch_dabble_direction(controller, "BACKWARD", "STOP")
    _dispatch_dabble_direction(controller, "LEFT", "STOP")
    _dispatch_dabble_direction(controller, "RIGHT", "STOP")
    _dispatch_dabble_direction(controller, "STOP", "RIGHT")

    assert controller.commands == [
        ("movement", "FORWARD"),
        ("movement", "BACKWARD"),
        ("actuator", "LEFT"),
        ("actuator", "RIGHT"),
        ("movement", "STOP"),
    ]


def test_switching_from_actuator_to_drive_stops_previous_output() -> None:
    class FakeController:
        def __init__(self) -> None:
            self.commands = []

        def set_actuator(self, direction: str) -> None:
            self.commands.append(("actuator", direction))

        def set_movement(self, direction: str) -> None:
            self.commands.append(("movement", direction))

    controller = FakeController()
    _dispatch_dabble_direction(controller, "FORWARD", "LEFT")

    assert controller.commands == [
        ("movement", "STOP"),
        ("movement", "FORWARD"),
    ]


def test_refreshing_same_actuator_direction_does_not_stop_it() -> None:
    class FakeController:
        def __init__(self) -> None:
            self.commands = []

        def set_actuator(self, direction: str) -> None:
            self.commands.append(("actuator", direction))

        def set_movement(self, direction: str) -> None:
            self.commands.append(("movement", direction))

    controller = FakeController()
    _dispatch_dabble_direction(controller, "LEFT", "LEFT")

    assert controller.commands == [("actuator", "LEFT")]


def test_ble_diagnostic_prints_dpad_changes_without_esp32(
    monkeypatch, capsys
) -> None:
    class FakeBluetooth:
        def __init__(self, gamepad_input) -> None:
            self.connection_checks = 0
            self.gamepad_input = gamepad_input

        async def start(self) -> None:
            print("Advertising over BLE")

        async def is_connected(self) -> bool:
            self.connection_checks += 1
            if self.connection_checks == 1:
                return False
            if self.connection_checks == 2:
                print("Connected over BLE")
                self.gamepad_input.receive(gamepad_frame(0x01))
                return True
            if self.connection_checks == 3:
                self.gamepad_input.receive(gamepad_frame(0x04))
                return True
            if self.connection_checks == 4:
                self.gamepad_input.receive(gamepad_frame(0x00))
                return True
            raise KeyboardInterrupt

        async def stop(self) -> None:
            pass

    async def no_wait(_seconds: float) -> None:
        pass

    monkeypatch.setattr(
        rpi_main,
        "ESP32Interface",
        lambda *_args: pytest.fail("BLE diagnostic must not open ESP32 serial"),
    )
    monkeypatch.setattr(rpi_main, "DabbleBLEServer", FakeBluetooth)
    monkeypatch.setattr(rpi_main.asyncio, "sleep", no_wait)

    with pytest.raises(KeyboardInterrupt):
        asyncio.run(rpi_main.run_ble_diagnostic())

    assert capsys.readouterr().out.splitlines() == [
        "Advertising over BLE",
        "Connected over BLE",
        "Press a D-pad button to display it here.",
        "D-pad UP pressed",
        "D-pad LEFT pressed",
        "D-pad: no single direction",
    ]


def test_ble_uart_write_characteristic_feeds_gamepad_parser(
    monkeypatch, capsys
) -> None:
    created_servers = []

    class FakeServer:
        def __init__(self, **kwargs) -> None:
            self.characteristics = []
            self.stopped = False
            self.connected = False
            created_servers.append(self)

        async def add_new_service(self, service_uuid: str) -> None:
            self.service_uuid = service_uuid

        async def add_new_characteristic(self, *args) -> None:
            self.characteristics.append(args)

        async def start(self) -> None:
            pass

        async def stop(self) -> None:
            self.stopped = True

        async def is_connected(self) -> bool:
            return self.connected

        def on_subscribe(self, characteristic, session) -> None:
            pass

        def on_unsubscribe(self, characteristic, session) -> None:
            pass

    fake_bless = ModuleType("bless")
    fake_bless.BlessServer = FakeServer
    fake_bless.GATTAttributePermissions = SimpleNamespace(
        readable=object(),
        writeable=object(),
    )
    fake_bless.GATTCharacteristicProperties = SimpleNamespace(
        notify=object(),
        write=object(),
    )
    monkeypatch.setitem(sys.modules, "bless", fake_bless)

    gamepad = DabbleGamepadInput()
    server = DabbleBLEServer(gamepad)
    asyncio.run(server.start())

    active_server = created_servers[0]
    active_server.write_request_func(
        SimpleNamespace(uuid="6E400002-B5A3-F393-E0A9-E50E24DCCA9E"),
        gamepad_frame(0x04),
    )
    assert asyncio.run(server.is_connected())
    assert gamepad.direction() == "LEFT"

    active_server.write_request_func(
        SimpleNamespace(uuid="6E400003-B5A3-F393-E0A9-E50E24DCCA9E"),
        gamepad_frame(0x08),
    )
    assert gamepad.direction() == "LEFT"

    active_server.on_unsubscribe(None, None)
    assert not asyncio.run(server.is_connected())
    assert gamepad.direction() == "STOP"

    asyncio.run(server.stop())
    assert active_server.stopped
    assert not asyncio.run(server.is_connected())
    assert capsys.readouterr().out.splitlines() == [
        "Advertising over BLE",
        "Connected over BLE",
    ]
