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


@pytest.mark.parametrize(
    ("enabled", "expected_command", "response"),
    [
        (True, b"PUMP,ON\n", b"PUMP_ON\n"),
        (False, b"PUMP,OFF\n", b"PUMP_OFF\n"),
    ],
)
def test_pump_command_returns_esp32_confirmation(
    monkeypatch, enabled, expected_command, response
) -> None:
    connection = FakeSerial(response)
    monkeypatch.setattr(
        "firmware.rpi.components.esp32_interface.serial.Serial",
        lambda **kwargs: connection,
    )
    interface = ESP32Interface("/dev/ttyACM0")

    assert interface.set_pump(enabled) == response.decode().strip()
    assert connection.writes == [expected_command]


def test_robot_controller_initialization_pings_esp32() -> None:
    class FakeESP32:
        def __init__(self) -> None:
            self.pinged = False
            self.pump_states = []

        def ping(self) -> None:
            self.pinged = True

        def set_pump(self, enabled: bool) -> str:
            self.pump_states.append(enabled)
            return "PUMP_OFF"

    esp32 = FakeESP32()

    RobotController(esp32).initialize()

    assert esp32.pinged
    assert esp32.pump_states == [False]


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


def test_terminal_mode_uses_expected_esp32_port(monkeypatch) -> None:
    opened_ports = []

    class FakeInterface:
        def __init__(self, port: str) -> None:
            opened_ports.append(port)

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback) -> None:
            pass

    class FakeController:
        def __init__(self, esp32) -> None:
            pass

        def initialize(self) -> None:
            pass

        def set_movement(self, direction: str) -> str:
            return "STOPPED"

    monkeypatch.setattr("sys.argv", ["main.py", "--mode", "terminal"])
    monkeypatch.delenv("SPRAYSHARK_SERIAL_PORT", raising=False)
    monkeypatch.setattr("builtins.input", lambda prompt: "quit")
    monkeypatch.setattr(rpi_main, "ESP32Interface", FakeInterface)
    monkeypatch.setattr(rpi_main, "RobotController", FakeController)

    assert rpi_main.main() == 0
    assert opened_ports == ["/dev/ttyACM0"]


def test_main_defaults_to_ble_control(monkeypatch) -> None:
    calls = []

    class FakeInterface:
        def __init__(self, port: str) -> None:
            calls.append(("port", port))

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc_value, traceback) -> None:
            pass

    class FakeController:
        def __init__(self, esp32) -> None:
            pass

        def initialize(self) -> None:
            calls.append(("initialize",))

        def set_movement(self, direction: str) -> str:
            calls.append(("movement", direction))
            return "STOPPED"

    async def fake_ble_control(controller, esp32) -> None:
        calls.append(("ble",))

    monkeypatch.setattr("sys.argv", ["main.py"])
    monkeypatch.delenv("SPRAYSHARK_SERIAL_PORT", raising=False)
    monkeypatch.setattr(rpi_main, "ESP32Interface", FakeInterface)
    monkeypatch.setattr(rpi_main, "RobotController", FakeController)
    monkeypatch.setattr(rpi_main, "run_ble_control", fake_ble_control)

    assert rpi_main.main() == 0
    assert calls == [
        ("port", "/dev/ttyACM0"),
        ("initialize",),
        ("movement", "STOP"),
        ("ble",),
    ]


def test_main_sends_terminal_commands_and_reports_responses(
    monkeypatch, capsys
) -> None:
    connection = FakeSerial(
        b"PONG\n",
        b"PUMP_OFF\n",
        b"MOVING_FORWARD\n",
        b"MOVING_BACKWARD\n",
        b"ACTUATOR_LEFT\n",
        b"ACTUATOR_RIGHT\n",
        b"STOPPED\n",
        b"STOPPED\n",
    )
    monkeypatch.setattr(
        "firmware.rpi.components.esp32_interface.serial.Serial",
        lambda **kwargs: connection,
    )
    monkeypatch.setattr("sys.argv", ["main.py", "--mode", "terminal"])
    monkeypatch.delenv("SPRAYSHARK_SERIAL_PORT", raising=False)
    commands = iter(["F", "B", "L", "R", "STOP", "QUIT"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(commands))

    assert rpi_main.main() == 0

    assert connection.writes == [
        b"PING\n",
        b"PUMP,OFF\n",
        b"FORWARD\n",
        b"BACKWARD\n",
        b"LEFT\n",
        b"RIGHT\n",
        b"STOP\n",
        b"STOP\n",
    ]
    assert connection.closed
    output = capsys.readouterr().out
    assert "ESP32: MOVING_FORWARD" in output
    assert "ESP32: MOVING_BACKWARD" in output
    assert "ESP32: ACTUATOR_LEFT" in output
    assert "ESP32: ACTUATOR_RIGHT" in output
