# SprayShark

SprayShark is an autonomous lawn-spraying robot project built around a Raspberry Pi host controller and an ESP32-S3 embedded controller. The repository contains the software stack for both layers, along with hardware documentation and interface specs for how the robot's control electronics, motors, and operator inputs fit together.

The system is designed to separate high-level control from low-level, time-sensitive hardware behavior:

- The Raspberry Pi coordinates application logic and operator input.
- The ESP32 manages direct motor and actuator control, safety checks, and serial communication.
- A RoboClaw motor controller handles the drive motors, while a pump and linear actuator are controlled as part of the spraying system.

## Project goal

SprayShark is intended to provide a practical platform for autonomous or semi-autonomous lawn care, combining:

- operator control via Bluetooth gamepad input,
- serial communication between the Pi and ESP32,
- embedded motion and safety logic,
- spraying hardware control,
- a modular codebase that can evolve toward more advanced autonomy.

## High-level architecture

The project is split into two firmware codebases that are deployed independently but must remain protocol-compatible:

### Raspberry Pi layer

The Raspberry Pi application is implemented in Python and acts as the supervisory layer. It receives external commands, coordinates the robot controller, and sends requests to the ESP32 over a serial link.

Responsibilities include:

- Bluetooth input handling
- operator command parsing
- robot state coordination
- serial command generation for the ESP32
- software-level safety monitoring and orchestration

Relevant files:

- `firmware/rpi/main.py`
- `firmware/rpi/robot_controller.py`
- `firmware/rpi/components/`

### ESP32 layer

The ESP32 codebase is implemented as Arduino-compatible firmware for low-level, real-time tasks such as motion control, serial command handling, and safety responses. It is the device that directly drives hardware and manages time-sensitive actions.

Responsibilities include:

- serial command reception from the Raspberry Pi
- movement and motor control
- actuator and spraying logic
- encoder feedback handling
- hardware safety checks

Relevant files:

- `firmware/esp32/esp32.ino`
- `firmware/esp32/communication.cpp`
- `firmware/esp32/movement.cpp`
- `firmware/esp32/safety.cpp`
- `firmware/esp32/spraying.cpp`

## Languages and stack

The repository spans multiple embedded and application languages:

- Python for the Raspberry Pi application and tests
- C++/Arduino for the ESP32 firmware
- serial protocols for device-to-device communication
- Bluetooth control input for operator commands

This is not a single-language project; it is a system-level robot control codebase that intentionally splits responsibilities across multiple hardware layers.

## Communication interfaces

SprayShark uses several communication paths that each need to stay consistent with their own specifications.

### 1. Bluetooth / Dabble control

The Raspberry Pi receives operator input over Bluetooth using the Dabble controller protocol. This app-level interface lets a phone or controller command the robot.

### 2. Raspberry Pi to ESP32 serial

The Raspberry Pi and ESP32 communicate over USB serial, using newline-terminated ASCII commands such as `PING`, `ACTUATOR,LEFT`, and `ACTUATOR,STOP`. The protocol is documented in [docs/interfaces/pi_esp32_serial.md](docs/interfaces/pi_esp32_serial.md).

### 3. ESP32 to RoboClaw motor controller

The ESP32 communicates with the RoboClaw motor controller through hardware UART using RoboClaw Packet Serial. This is the low-level motion interface used to command the drive motors.

See:

- [docs/interfaces/index.md](docs/interfaces/index.md)
- [docs/interfaces/dabble_bluetooth.md](docs/interfaces/dabble_bluetooth.md)
- [docs/interfaces/pi_esp32_serial.md](docs/interfaces/pi_esp32_serial.md)
- [docs/interfaces/esp32_roboclaw.md](docs/interfaces/esp32_roboclaw.md)

## Hardware used

The current project documentation describes the following hardware stack:

- Raspberry Pi 5 as the high-level controller
- ESP32-S3 as the embedded controller
- RoboClaw 2x30A motor controller for the drive motors
- Two brushed DC drive motors with encoders
- Two 25.6 V, 9 Ah batteries connected in parallel
- 12 V linear actuator with a 50 mm stroke
- IBT-2 / BTS7960 driver for actuator control
- Spray pump controlled through a relay or MOSFET-style switching circuit

A full hardware overview and pinning guidance are in:

- [docs/hardware/overview.md](docs/hardware/overview.md)
- [docs/hardware/motor_pinout.md](docs/hardware/motor_pinout.md)
- [docs/hardware/esp32_pinout.md](docs/hardware/esp32_pinout.md)

## Repository structure

```text
SprayShark/
├── docs/                       # Project documentation, hardware specs, and interface contracts
│   ├── architecture.md
│   ├── index.md
│   ├── quality.md
│   ├── hardware/
│   ├── interfaces/
│   └── design_docs/
├── firmware/
│   ├── esp32/                  # ESP32 firmware and low-level control logic
│   └── rpi/                   # Raspberry Pi application and Python tests
├── tests/                      # Hardware and protocol test sketches/scripts
├── README.md
├── .gitignore
└── .pytest_cache/
```

## Safety and verification

This project includes explicit hardware and software safety concerns. The repository documentation emphasizes layered safety, with checks at both the Raspberry Pi and ESP32 levels, and warns that embedded safety behavior should not rely only on a single control layer or communication link.

For implementation and verification guidance, see [docs/quality.md](docs/quality.md).

## Getting started

To run the Python-side verification for the Raspberry Pi codebase:

```bash
python -m pytest firmware/rpi/
```

To compile the ESP32 firmware:

```bash
arduino-cli compile --fqbn esp32:esp32:esp32s3 firmware/esp32
```

These commands are the project's documented starting point for validating the software changes in each layer.

## Documentation map

For deeper technical detail, start here:

- [docs/index.md](docs/index.md)
- [docs/architecture.md](docs/architecture.md)
- [docs/hardware/overview.md](docs/hardware/overview.md)
- [docs/interfaces/index.md](docs/interfaces/index.md)
- [docs/quality.md](docs/quality.md)

This project is still an evolving robotics platform, so the most important thing to keep in mind is that the codebase is a multi-device control system: the Raspberry Pi orchestrates behavior, the ESP32 executes hardware-critical control, and the interfaces between them must remain aligned.
