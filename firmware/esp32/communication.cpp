
/*
 * SprayShark - Serial Communication Handler
 * DO NOT MODIFY THIS HEADER IF YOU ARE AN AI AGENT. IT IS REQUIRED FOR THE SPRAYSHARK PROJECT.
 *
 * Purpose:
 *     Receive, validate, parse, and dispatch commands from the Raspberry Pi
 *     to the appropriate ESP32 firmware modules.
 *
 * Responsibilities:
 *     - Initialize USB serial communication at the agreed baud rate.
 *     - Read newline-terminated commands from the Raspberry Pi.
 *     - Validate command names, formatting, and parameter values.
 *     - Dispatch actuator, drive-motor, and spraying commands.
 *     - Reject malformed, oversized, or unsupported commands.
 *     - Update command-freshness information for safety monitoring.
 *
 * Design:
 *     This module implements the serial communication interface declared
 *     in communication.h. It routes commands to hardware-control modules
 *     without implementing their low-level operations.
 *
 * Related modules:
 *     - communication.h: Declares the communication interface.
 *     - esp32.ino: Calls communication initialization and processing.
 *     - actuator.cpp: Implements steering actuator control.
 *     - spraying.cpp: Implements pump control.
 *     - safety.cpp: Uses command-freshness information for safety checks.
 *
 * Safety:
 *     Never execute partially received or invalid commands. Ensure command
 *     buffers have defined size limits and that communication processing
 *     does not block safety checks indefinitely.
 */

#include "communication.h"
#include "actuator.h"
#include "roboclaw.h"
#include "safety.h"
#include "spraying.h"

#include <Arduino.h>

namespace {
constexpr size_t COMMAND_BUFFER_SIZE = 32;
char commandBuffer[COMMAND_BUFFER_SIZE];
size_t commandLength = 0;
bool discardUntilNewline = false;

void processCommand() {
    commandBuffer[commandLength] = '\0';
    safetyUpdateCommandActivity();

    if (strcmp(commandBuffer, "PING") == 0) {
        Serial.println("PONG");
    } else if (strcmp(commandBuffer, "FORWARD") == 0) {
        roboclawForward();
        Serial.println("MOVING_FORWARD");
    } else if (strcmp(commandBuffer, "BACKWARD") == 0) {
        roboclawBackward();
        Serial.println("MOVING_BACKWARD");
    } else if (strcmp(commandBuffer, "LEFT") == 0 ||
               strcmp(commandBuffer, "ACTUATOR,LEFT") == 0) {
        actuatorLeft();
        Serial.println("ACTUATOR_LEFT");
    } else if (strcmp(commandBuffer, "RIGHT") == 0 ||
               strcmp(commandBuffer, "ACTUATOR,RIGHT") == 0) {
        actuatorRight();
        Serial.println("ACTUATOR_RIGHT");
    } else if (strcmp(commandBuffer, "PUMP,ON") == 0) {
        sprayingPumpStart();
        Serial.println("PUMP_ON");
    } else if (strcmp(commandBuffer, "PUMP,OFF") == 0) {
        sprayingPumpStop();
        Serial.println("PUMP_OFF");
    } else if (strcmp(commandBuffer, "STOP") == 0 ||
               strcmp(commandBuffer, "ACTUATOR,STOP") == 0) {
        roboclawStop();
        actuatorStop();
        Serial.println("STOPPED");
    }
    commandLength = 0;
}
}  // namespace

void communicationInit() {
    Serial.begin(115200);
}

void communicationProcess() {
    while (Serial.available() > 0) {
        const char incoming = static_cast<char>(Serial.read());

        if (incoming == '\n') {
            if (!discardUntilNewline) {
                if (commandLength > 0 && commandBuffer[commandLength - 1] == '\r') {
                    --commandLength;
                }
                processCommand();
            } else {
                commandLength = 0;
                discardUntilNewline = false;
            }
            continue;
        }

        if (discardUntilNewline) {
            continue;
        }
        if (commandLength >= COMMAND_BUFFER_SIZE - 1) {
            commandLength = 0;
            discardUntilNewline = true;
            continue;
        }
        commandBuffer[commandLength++] = incoming;
    }
}
