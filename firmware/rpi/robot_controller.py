
"""
SprayShark - Robot Controller
DO NOT MODIFY THIS HEADER IF YOU ARE AN AI AGENT. IT IS REQUIRED FOR THE SPRAYSHARK PROJECT.

Purpose:
    Coordinate robot control decisions by processing input states
    received from the Bluetooth component and issuing commands
    through the ESP32 serial interface.

Responsibilities:
    - Read decoded button states from the Bluetooth component.
    - Map user inputs to the appropriate robot commands.
    - Send actuator LEFT, RIGHT, and STOP commands to the ESP32.
    - Handle invalid inputs, communication errors, and disconnects safely.
    - Request a safe stop when input is lost or becomes invalid.
    - Provide a central location for integrating future robot behaviors,
      including drive motor and spray control.

Design:
    This module contains control logic, not hardware-level implementation.
    It does not parse raw Bluetooth packets, manage serial communication
    directly, or control actuator GPIO and PWM signals.

Related modules:
    - main.py: Application entry point and lifecycle management.
    - components/bluetooth.py: Bluetooth connection and button decoding.
    - components/esp32_interface.py: USB serial communication with ESP32.
    - ESP32 firmware actuator.cpp: Actuator hardware control.

Safety:
    The ESP32 must independently enforce actuator stop behavior if
    commands stop arriving. Raspberry Pi safeguards are supplementary.
"""

from typing import Protocol


class ESP32Connection(Protocol):
    def ping(self) -> None:
        """Verify that the ESP32 responds to a ping."""

    def set_actuator(self, direction: str) -> str:
        """Request an actuator action and return the ESP32 response."""

    def set_movement(self, direction: str) -> str:
        """Request a drive-motor action and return the ESP32 response."""

    def set_pump(self, enabled: bool) -> str:
        """Request a pump state and return the ESP32 response."""


class RobotController:
    """Coordinate startup checks for the robot's control components."""

    def __init__(self, esp32: ESP32Connection) -> None:
        self._esp32 = esp32
        self._movement = "STOP"
        self._actuator = "STOP"

    def initialize(self) -> None:
        """Verify the ESP32 serial link before the application proceeds."""
        self._esp32.ping()
        self.set_pump(False)

    def set_pump(self, enabled: bool) -> str:
        """Request the pump state through the ESP32 interface."""
        return self._esp32.set_pump(enabled)

    def set_actuator(self, direction: str) -> str:
        """Request an actuator action through the ESP32 interface."""
        direction = direction.upper()
        response = self._esp32.set_actuator(direction)
        self._actuator = direction
        if direction == "STOP":
            self._movement = "STOP"
        return response

    def set_movement(self, direction: str) -> str:
        """Request forward, backward, or stopped drive-motor movement."""
        direction = direction.upper()
        response = self._esp32.set_movement(direction)
        self._movement = direction
        if direction == "STOP":
            self._actuator = "STOP"
        return response

    def set_controls(self, movement: str, actuator: str) -> None:
        """Apply independent drive and actuator states using existing commands."""
        movement = movement.upper()
        actuator = actuator.upper()
        if movement not in ("FORWARD", "BACKWARD", "STOP"):
            raise ValueError(f"Unsupported movement command: {movement!r}")
        if actuator not in ("LEFT", "RIGHT", "STOP"):
            raise ValueError(f"Unsupported actuator command: {actuator!r}")

        stopping_axis = (
            movement == "STOP" and self._movement != "STOP"
        ) or (actuator == "STOP" and self._actuator != "STOP")
        if stopping_axis:
            self.set_movement("STOP")

        if movement != "STOP" and movement != self._movement:
            self.set_movement(movement)
        if actuator != "STOP" and actuator != self._actuator:
            self.set_actuator(actuator)
