# Proposed ESP32-S3 Pin Assignment

> GPIO 42 and the active-high, 3.3 V-compatible relay input behavior were
> confirmed by the operator. Other assignments remain proposed, and combined
> wiring has not been validated on hardware.

| ESP32-S3 GPIO | Connect to | Purpose |
| --- | --- | --- |
| GPIO 17 (TX) | RoboClaw S1 (receives commands) | Send motor commands |
| GPIO 16 (RX) | RoboClaw S2, through suitable level protection (sends replies to ESP32) | Receive RoboClaw replies |
| GND | RoboClaw signal GND (−) | Common signal reference |
| GPIO 1 | IBT-2 RPWM | Actuator extend command |
| GPIO 2 | IBT-2 LPWM | Actuator retract command |
| GPIO 4 | IBT-2 R_EN | Enable right bridge |
| GPIO 5 | IBT-2 L_EN | Enable left bridge |
| GPIO 6 | IBT-2 R_IS, after checking signal circuitry | Extend-side current sensing |
| GPIO 7 | IBT-2 L_IS, after checking signal circuitry | Retract-side current sensing |
| GPIO 42 | Active-high, 3.3 V-compatible relay control input | Spray pump ON/OFF |
| GND | IBT-2 logic GND and relay control-input GND | Shared signal reference |