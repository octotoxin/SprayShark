import pytest

from firmware.rpi import main as rpi_main
from firmware.rpi.components.esp32_interface import ESP32Interface
from firmware.rpi.robot_controller import RobotController


class FakeSerial:
    def __init__(self, *responses: bytes) -> None:
        self.responses = list(responses)
        self.writes = []
        self.closed = False

    def reset_input_buffer(self) -> None:
        pass

    def write(self, data: bytes) -> int:
        self.writes.append(data)
        return len(data)

    def flush(self) -> None:
        pass

    def readline(self) -> bytes:
        return self.responses.pop(0)

    def close(self) -> None:
        self.closed = True


def test_ping_sends_newline_terminated_command_and_accepts_pong(monkeypatch) -> None:
    connection = FakeSerial(b"PONG\r\n")
    monkeypatch.setattr("firmware.rpi.components.esp32_interface.serial.Serial",
                        lambda **kwargs: connection)

    with ESP32Interface("/dev/ttyUSB0") as interface:
        interface.ping()

    assert connection.writes == [b"PING\n"]
    assert connection.closed


def test_ping_reports_timeout(monkeypatch) -> None:
    connection = FakeSerial(b"")
    monkeypatch.setattr("firmware.rpi.components.esp32_interface.serial.Serial",
                        lambda **kwargs: connection)
    interface = ESP32Interface("/dev/ttyUSB0")

    with pytest.raises(TimeoutError, match="PONG"):
        interface.ping()


def test_ping_rejects_unexpected_response(monkeypatch) -> None:
    connection = FakeSerial(b"NOT-PONG\n")
    monkeypatch.setattr("firmware.rpi.components.esp32_interface.serial.Serial",
                        lambda **kwargs: connection)
    interface = ESP32Interface("/dev/ttyUSB0")

    with pytest.raises(RuntimeError, match="Unexpected response"):
        interface.ping()


@pytest.mark.parametrize(
    ("direction", "expected_command", "response"),
    [
        ("LEFT", b"LEFT\n", b"ACTUATOR_LEFT\n"),
        ("RIGHT", b"RIGHT\n", b"ACTUATOR_RIGHT\n"),
        ("STOP", b"STOP\n", b"STOPPED\n"),
    ],
)
def test_actuator_command_returns_esp32_confirmation(
    monkeypatch, direction, expected_command, response
) -> None:
    connection = FakeSerial(response)
    monkeypatch.setattr(
        "firmware.rpi.components.esp32_interface.serial.Serial",
        lambda **kwargs: connection,
    )
    interface = ESP32Interface("/dev/ttyACM0")

    assert interface.set_actuator(direction) == response.decode().strip()
    assert connection.writes == [expected_command]


def test_actuator_command_rejects_invalid_direction(monkeypatch) -> None:
    connection = FakeSerial()
    monkeypatch.setattr(
        "firmware.rpi.components.esp32_interface.serial.Serial",
        lambda **kwargs: connection,
    )
    interface = ESP32Interface("/dev/ttyACM0")

    with pytest.raises(ValueError, match="Unsupported actuator command"):
        interface.set_actuator("FORWARD")
    assert connection.writes == []


def test_actuator_command_rejects_unexpected_confirmation(monkeypatch) -> None:
    connection = FakeSerial(b"STOPPED\n")
    monkeypatch.setattr(
        "firmware.rpi.components.esp32_interface.serial.Serial",
        lambda **kwargs: connection,
    )
    interface = ESP32Interface("/dev/ttyACM0")

    with pytest.raises(RuntimeError, match="Unexpected response"):
        interface.set_actuator("LEFT")


def test_robot_controller_initialization_pings_esp32() -> None:
    class FakeESP32:
        pinged = False

        def ping(self) -> None:
            self.pinged = True

    esp32 = FakeESP32()

    RobotController(esp32).initialize()

    assert esp32.pinged


def test_robot_controller_forwards_actuator_command() -> None:
    class FakeESP32:
        def set_actuator(self, direction: str) -> str:
            return f"MOCK_ACTUATOR,{direction}"

    controller = RobotController(FakeESP32())

    assert controller.set_actuator("LEFT") == "MOCK_ACTUATOR,LEFT"


@pytest.mark.parametrize(
    ("direction", "expected_command", "response"),
    [
        ("FORWARD", b"FORWARD\n", b"MOVING_FORWARD\n"),
        ("BACKWARD", b"BACKWARD\n", b"MOVING_BACKWARD\n"),
        ("STOP", b"STOP\n", b"STOPPED\n"),
    ],
)
def test_movement_command_returns_esp32_confirmation(
    monkeypatch, direction, expected_command, response
) -> None:
    connection = FakeSerial(response)
    monkeypatch.setattr(
        "firmware.rpi.components.esp32_interface.serial.Serial",
        lambda **kwargs: connection,
    )
    interface = ESP32Interface("/dev/ttyACM0")

    assert interface.set_movement(direction) == response.decode().strip()
    assert connection.writes == [expected_command]


def test_movement_command_rejects_invalid_direction(monkeypatch) -> None:
    connection = FakeSerial()
    monkeypatch.setattr(
        "firmware.rpi.components.esp32_interface.serial.Serial",
        lambda **kwargs: connection,
    )
    interface = ESP32Interface("/dev/ttyACM0")

    with pytest.raises(ValueError, match="Unsupported movement command"):
        interface.set_movement("LEFT")
    assert connection.writes == []


def test_main_starts_dabble_on_default_esp32_port(monkeypatch) -> None:
    started_ports = []

    async def fake_run_dabble(port: str) -> None:
        started_ports.append(port)

    monkeypatch.setattr("sys.argv", ["main.py"])
    monkeypatch.delenv("SPRAYSHARK_SERIAL_PORT", raising=False)
    monkeypatch.setattr(rpi_main, "run_dabble", fake_run_dabble)

    assert rpi_main.main() == 0
    assert started_ports == ["/dev/ttyACM0"]


def test_main_starts_ble_diagnostic_without_esp32_port(monkeypatch) -> None:
    started = []

    async def fake_run_ble_diagnostic() -> None:
        started.append(True)

    monkeypatch.setattr("sys.argv", ["main.py", "--ble-diagnostic"])
    monkeypatch.setattr(rpi_main, "run_ble_diagnostic", fake_run_ble_diagnostic)

    assert rpi_main.main() == 0
    assert started == [True]
