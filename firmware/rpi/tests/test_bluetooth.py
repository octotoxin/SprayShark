import asyncio
import sys
from types import ModuleType, SimpleNamespace

from firmware.rpi.components.bluetooth import DabbleBLEServer, DabbleGamepadInput
from firmware.rpi.main import _actuator_command_due


def gamepad_frame(dpad_buttons: int) -> bytes:
    return bytes((0xFF, 0x01, 0x01, 0x01, 0x02, 0x00, dpad_buttons, 0x00))


def test_gamepad_parser_handles_partial_and_concatenated_frames() -> None:
    gamepad = DabbleGamepadInput()

    gamepad.receive(gamepad_frame(0x04)[:3])
    assert gamepad.direction() == "STOP"

    gamepad.receive(gamepad_frame(0x04)[3:] + gamepad_frame(0x08))
    assert gamepad.direction() == "RIGHT"


def test_gamepad_release_stops_and_both_buttons_do_not_move() -> None:
    gamepad = DabbleGamepadInput()

    gamepad.receive(gamepad_frame(0x04))
    assert gamepad.direction() == "LEFT"

    gamepad.receive(gamepad_frame(0x00))
    assert gamepad.direction() == "STOP"

    gamepad.receive(gamepad_frame(0x0C))
    assert gamepad.direction() == "STOP"


def test_gamepad_input_stops_when_packets_go_stale(monkeypatch) -> None:
    now = [10.0]
    monkeypatch.setattr(
        "firmware.rpi.components.bluetooth.time.monotonic",
        lambda: now[0],
    )
    gamepad = DabbleGamepadInput()

    gamepad.receive(gamepad_frame(0x08))
    assert gamepad.direction() == "RIGHT"

    now[0] += 1.0
    assert gamepad.direction() == "STOP"


def test_gamepad_parser_resynchronizes_after_invalid_frame() -> None:
    gamepad = DabbleGamepadInput()

    gamepad.receive(b"\xFF\x01\x01\xFF" + gamepad_frame(0x04))

    assert gamepad.direction() == "LEFT"


def test_held_direction_is_refreshed_but_stop_is_not_repeated() -> None:
    assert _actuator_command_due("LEFT", "STOP", 0.0, 0.0)
    assert not _actuator_command_due("LEFT", "LEFT", 0.0, 0.49)
    assert _actuator_command_due("LEFT", "LEFT", 0.0, 0.5)
    assert _actuator_command_due("RIGHT", "LEFT", 0.5, 0.6)
    assert _actuator_command_due("STOP", "RIGHT", 0.6, 0.7)
    assert not _actuator_command_due("STOP", "STOP", 0.0, 10.0)


def test_ble_uart_write_characteristic_feeds_gamepad_parser(monkeypatch) -> None:
    created_servers = []

    class FakeServer:
        def __init__(self, **kwargs) -> None:
            self.characteristics = []
            self.stopped = False
            created_servers.append(self)

        async def add_new_service(self, service_uuid: str) -> None:
            self.service_uuid = service_uuid

        async def add_new_characteristic(self, *args) -> None:
            self.characteristics.append(args)

        async def start(self) -> None:
            pass

        async def stop(self) -> None:
            self.stopped = True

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
    assert gamepad.direction() == "LEFT"

    active_server.write_request_func(
        SimpleNamespace(uuid="6E400003-B5A3-F393-E0A9-E50E24DCCA9E"),
        gamepad_frame(0x08),
    )
    assert gamepad.direction() == "LEFT"

    asyncio.run(server.stop())
    assert active_server.stopped
