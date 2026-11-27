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
constexpr int16_t MAX_MOTOR_DUTY = 32767;
constexpr uint32_t RAMP_INTERVAL_MS = 20;
constexpr int16_t DUTY_STEP = 546;

HardwareSerial roboclawSerial(2);
Basicmicro roboclaw(&roboclawSerial, 10000);
int16_t currentDuty = 0;
int16_t targetDuty = 0;
uint32_t lastRampMillis = 0;
}  // namespace

void roboclawInit() {
    roboclawSerial.begin(
        ROBOCLAW_BAUD,
        SERIAL_8N1,
        ROBOCLAW_RX_PIN,
        ROBOCLAW_TX_PIN
    );
    currentDuty = 0;
    targetDuty = 0;
    lastRampMillis = millis();
    roboclawEmergencyStop();
}

void roboclawForward() {
    targetDuty = MAX_MOTOR_DUTY;
}

void roboclawBackward() {
    targetDuty = -MAX_MOTOR_DUTY;
}

void roboclawStop() {
    targetDuty = 0;
}

void roboclawEmergencyStop() {
    currentDuty = 0;
    targetDuty = 0;
    lastRampMillis = millis();
    roboclaw.DutyM1M2(ROBOCLAW_ADDRESS, 0, 0);
}

void roboclawUpdate() {
    const uint32_t now = millis();
    if (now - lastRampMillis < RAMP_INTERVAL_MS || currentDuty == targetDuty) {
        return;
    }

    lastRampMillis = now;
    int32_t nextDuty = currentDuty;
    if (currentDuty < targetDuty) {
        nextDuty += DUTY_STEP;
        if (nextDuty > targetDuty) {
            nextDuty = targetDuty;
        }
    } else {
        nextDuty -= DUTY_STEP;
        if (nextDuty < targetDuty) {
            nextDuty = targetDuty;
        }
    }

    currentDuty = static_cast<int16_t>(nextDuty);
    roboclaw.DutyM1M2(ROBOCLAW_ADDRESS, currentDuty, currentDuty);
}
