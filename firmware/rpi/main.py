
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
import logging
import os
import time

if __package__:
    from .components.bluetooth import DabbleBLEServer, DabbleGamepadInput
    from .components.esp32_interface import ESP32Interface
    from .robot_controller import RobotController
else:
    from components.bluetooth import DabbleBLEServer, DabbleGamepadInput
    from components.esp32_interface import ESP32Interface
    from robot_controller import RobotController


_COMMAND_REFRESH_SECONDS = 0.5
_DPAD_BUTTON_NAMES = {
    "FORWARD": "UP",
    "BACKWARD": "DOWN",
    "LEFT": "LEFT",
    "RIGHT": "RIGHT",
}


def _direction_command_due(
    direction: str,
    last_command: str,
    last_command_time: float,
    now: float,
) -> bool:
    return direction != last_command or (
        direction != "STOP"
        and now - last_command_time >= _COMMAND_REFRESH_SECONDS
    )


def _dispatch_dabble_direction(
    controller: RobotController,
    direction: str,
    previous_direction: str,
) -> None:
    previous_is_actuator = previous_direction in ("LEFT", "RIGHT")
    direction_is_actuator = direction in ("LEFT", "RIGHT")
    if (
        direction != "STOP"
        and previous_direction != "STOP"
        and previous_is_actuator != direction_is_actuator
    ):
        controller.set_movement("STOP")
    if direction in ("LEFT", "RIGHT"):
        controller.set_actuator(direction)
    else:
        controller.set_movement(direction)


async def run_dabble(port: str) -> None:
    with ESP32Interface(port) as esp32:
        controller = RobotController(esp32)
        controller.initialize()
        gamepad_input = DabbleGamepadInput()
        bluetooth = DabbleBLEServer(gamepad_input)
        last_command = "STOP"
        last_command_time = time.monotonic()
        was_connected = False

        try:
            await bluetooth.start()
            while True:
                connected = await bluetooth.is_connected()
                if connected:
                    if not was_connected:
                        print("Use the D-pad to move the robot.")
                    direction = gamepad_input.direction()
                else:
                    gamepad_input.reset()
                    direction = "STOP"
                was_connected = connected
                now = time.monotonic()
                if _direction_command_due(
                    direction, last_command, last_command_time, now
                ):
                    _dispatch_dabble_direction(
                        controller, direction, last_command
                    )
                    last_command = direction
                    last_command_time = now
                await asyncio.sleep(0.05)
        finally:
            try:
                await bluetooth.stop()
            finally:
                try:
                    controller.set_actuator("STOP")
                except (OSError, TimeoutError, RuntimeError) as error:
                    logging.error(
                        "Failed to stop the actuator during shutdown: %s", error
                    )


async def run_ble_diagnostic() -> None:
    gamepad_input = DabbleGamepadInput()
    bluetooth = DabbleBLEServer(gamepad_input)
    was_connected = False
    last_direction = "STOP"

    try:
        await bluetooth.start()
        while True:
            connected = await bluetooth.is_connected()
            if connected:
                if not was_connected:
                    print("Press a D-pad button to display it here.")
                    last_direction = "STOP"
                direction = gamepad_input.direction()
                if direction != last_direction:
                    if direction == "STOP":
                        print("D-pad: no single direction")
                    else:
                        print(f"D-pad {_DPAD_BUTTON_NAMES[direction]} pressed")
                    last_direction = direction
            else:
                gamepad_input.reset()
                last_direction = "STOP"
            was_connected = connected
            await asyncio.sleep(0.05)
    finally:
        await bluetooth.stop()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Start the SprayShark Dabble BLE controller."
    )
    parser.add_argument(
        "--port",
        default=os.environ.get("SPRAYSHARK_SERIAL_PORT", "/dev/ttyACM0"),
        help=(
            "ESP32 serial device (default: /dev/ttyACM0; "
            "overridden by SPRAYSHARK_SERIAL_PORT)"
        ),
    )
    parser.add_argument(
        "--ble-diagnostic",
        action="store_true",
        help=(
            "advertise over BLE and print D-pad input without connecting "
            "to the ESP32"
        ),
    )
    args = parser.parse_args()

    try:
        if args.ble_diagnostic:
            asyncio.run(run_ble_diagnostic())
        else:
            asyncio.run(run_dabble(args.port))
    except KeyboardInterrupt:
        return 0
    except (OSError, TimeoutError, RuntimeError) as error:
        parser.exit(1, f"SprayShark startup failed: {error}\n")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
