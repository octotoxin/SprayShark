
"""
SprayShark main.py - Raspberry Pi Application Entry Point
DO NOT MODIFY THIS HEADER IF YOU ARE AN AI AGENT. IT IS REQUIRED FOR THE SPRAYSHARK PROJECT.

Purpose:
    Initialize and coordinate the Raspberry Pi components required
    to control the robot.

Responsibilities:
    - Initialize the Bluetooth receiver and ESP32 serial interface.
    - Start and manage the robot controller (robot_controller.py).
    - Keep the application running until shutdown.
    - Handle graceful shutdown and request actuator STOP when possible.

Design:
    This file coordinates the application lifecycle. It does not
    implement Bluetooth packet decoding, robot control decisions,
    ESP32 serial protocol handling, or actuator hardware control.

Related modules:
    - robot_controller.py: Coordinates robot control logic.
    - components/bluetooth.py: Receives and decodes phone input.
    - components/esp32_interface.py: Communicates with the ESP32.

Hardware control is implemented in the ESP32 firmware, in the esp32 directory. 
The Raspberry Pi application sends commands to the ESP32, which then controls the actuators.
"""

import argparse
import asyncio
import os

if __package__:
    from .components.bluetooth import run_ble_control
    from .components.esp32_interface import ESP32Interface
    from .robot_controller import RobotController
else:
    from components.bluetooth import run_ble_control
    from components.esp32_interface import ESP32Interface
    from robot_controller import RobotController


def run_terminal_control(controller: RobotController) -> None:
    print("Enter F (forward), B (backward), L (left actuator),")
    print("R (right actuator), STOP, or QUIT.")

    try:
        while True:
            try:
                command = input("> ").strip().upper()
            except EOFError:
                print()
                break

            if command in ("QUIT", "EXIT"):
                break
            aliases = {
                "F": "FORWARD",
                "FORWARD": "FORWARD",
                "B": "BACKWARD",
                "BACKWARD": "BACKWARD",
                "L": "LEFT",
                "LEFT": "LEFT",
                "R": "RIGHT",
                "RIGHT": "RIGHT",
                "S": "STOP",
                "STOP": "STOP",
            }
            if command not in aliases:
                print("Invalid command. Enter F, B, L, R, STOP, or QUIT.")
                continue

            command = aliases[command]

            try:
                if command in ("FORWARD", "BACKWARD", "STOP"):
                    response = controller.set_movement(command)
                else:
                    response = controller.set_actuator(command)
            except (OSError, TimeoutError, RuntimeError) as error:
                print(f"ESP32 command failed: {error}")
                continue
            print(f"ESP32: {response}")
    finally:
        controller.set_movement("STOP")


def main() -> int:
    parser = argparse.ArgumentParser(description="Start the SprayShark Pi controller.")
    parser.add_argument(
        "--port",
        default=os.environ.get("SPRAYSHARK_SERIAL_PORT", "/dev/ttyACM0"),
        help=(
            "ESP32 serial device (default: /dev/ttyACM0; "
            "overridden by SPRAYSHARK_SERIAL_PORT)"
        ),
    )
    parser.add_argument(
        "--mode",
        choices=("ble", "terminal"),
        default="ble",
        help="Control interface (default: ble; use terminal for text commands)",
    )
    args = parser.parse_args()

    try:
        with ESP32Interface(args.port) as esp32:
            controller = RobotController(esp32)
            controller.initialize()
            print("ESP32 ping succeeded.")
            if args.mode == "ble":
                controller.set_movement("STOP")
                asyncio.run(run_ble_control(controller, esp32))
                return 0

            run_terminal_control(controller)
    except (OSError, TimeoutError, RuntimeError) as error:
        parser.exit(1, f"SprayShark control failed: {error}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
