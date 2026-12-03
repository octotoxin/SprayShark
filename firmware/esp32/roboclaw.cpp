/*
 * SprayShark - Basicmicro RoboClaw Motor Control
 */

#include "roboclaw.h"

#include <Arduino.h>
#include <HardwareSerial.h>
#include <Basicmicro.h>

namespace {
constexpr uint8_t ROBOCLAW_ADDRESS = 0x80;
constexpr uint32_t ROBOCLAW_BAUD = 38400;
constexpr int ROBOCLAW_RX_PIN = 16;
constexpr int ROBOCLAW_TX_PIN = 17;
constexpr int16_t MOTOR_DUTY = 20000;

HardwareSerial roboclawSerial(2);
Basicmicro roboclaw(&roboclawSerial, 10000);
}  // namespace

void roboclawInit() {
    roboclawSerial.begin(
        ROBOCLAW_BAUD,
        SERIAL_8N1,
        ROBOCLAW_RX_PIN,
        ROBOCLAW_TX_PIN
    );
    roboclawStop();
}

void roboclawForward() {
    roboclaw.DutyM1M2(
        ROBOCLAW_ADDRESS,
        -MOTOR_DUTY,
        -MOTOR_DUTY
    );
}

void roboclawBackward() {
    roboclaw.DutyM1M2(
        ROBOCLAW_ADDRESS,
        MOTOR_DUTY,
        MOTOR_DUTY
    );
}

void roboclawStop() {
    roboclaw.DutyM1M2(ROBOCLAW_ADDRESS, 0, 0);
}
