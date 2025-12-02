import Jetson.GPIO as GPIO
import os
import random
import time
from threading import Thread, Event
from pin_configuration.check_pins import verify_pin_mode

LEFT_EYE_PIN = 26   # Output pin for the left eye led. This is an SPI pin, but it is disabled such that it can be used as a GPIO pin
RIGHT_EYE_PIN = 31  # Output pin for the right eye led. This is a GPIO pin

class Eyes:
    def __init__(self, blink_duration=0.1, min_interval=1.0, max_interval=4.0):
        # Setup GPIO board mode
        GPIO.setmode(GPIO.BOARD)

        # Verify pin modes to ensure they are set correctly in hardware, before setting them up
        verify_pin_mode(LEFT_EYE_PIN, GPIO.OUT, GPIO.getmode())
        verify_pin_mode(RIGHT_EYE_PIN, GPIO.OUT, GPIO.getmode())
        
        # Setup output pins for left and right eyes
        GPIO.setup(LEFT_EYE_PIN, GPIO.OUT, initial=GPIO.HIGH)
        GPIO.setup(RIGHT_EYE_PIN, GPIO.OUT, initial=GPIO.HIGH)

        self.blink_duration = blink_duration
        self.min_interval = min_interval
        self.max_interval = max_interval

        self._stop_event = Event()
        self._thread = Thread(target=self.run, daemon=True)
        self._thread.start()

    def _set_eyes(self, state):
        # GPIO.output accepts boolean or 1/0
        GPIO.output(LEFT_EYE_PIN, state)
        GPIO.output(RIGHT_EYE_PIN, state)

    def run(self):
        try:
            while not self._stop_event.is_set():
                # Blink logic: Close eyes (False), wait, Open (True), wait
                print("Eyes blinking!")

                self._set_eyes(False)
                time.sleep(self.blink_duration)
                self._set_eyes(True)
                
                next_blink = random.uniform(self.min_interval, self.max_interval)
                # Check stop event periodically during long sleeps if needed, 
                # but for 1-4s, a simple sleep is usually fine.
                if self._stop_event.wait(timeout=next_blink):
                    break
                    
        except Exception as err:
            print(f"Error in eye thread: {err}")
            self._stop_event.set()

    def stop(self):
        self._stop_event.set()
        self._thread.join()
        
        # Turn off eyes before cleanup
        self._set_eyes(False)
        
        # Cleanup GPIO settings specifically for these pins
        GPIO.cleanup([LEFT_EYE_PIN, RIGHT_EYE_PIN])

if __name__ == "__main__":
    if os.geteuid() != 0:
        raise PermissionError("Root permissions are required to run this script.")

    try:
        eyes = Eyes()
        print("Eyes running. Press Ctrl+C to stop.")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        # Ensure 'eyes' exists before stopping to avoid error on startup crash
        if 'eyes' in locals():
            eyes.stop()
            # Final global cleanup to be safe
            GPIO.cleanup()