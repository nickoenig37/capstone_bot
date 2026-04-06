import board
import digitalio
import random
import time
from threading import Thread, Event

LEFT_EYE_PIN = board.D7   # Output pin for the left eye led. This is an SPI pin, but it is disabled such that it can be used as a GPIO pin. Using pin 26, which maps to D7
RIGHT_EYE_PIN = board.D6  # Output pin for the right eye led. This is a GPIO pin. Using pin 31, which maps to D6

class Eyes:
    def __init__(self, blink_duration=0.1, min_interval=5.0, max_interval=10.0):
        # Setup left eye
        try:
            self.left_eye = digitalio.DigitalInOut(LEFT_EYE_PIN)
            self.left_eye.direction = digitalio.Direction.OUTPUT
            self.left_eye.value = True  # Initial state HIGH (Open)
        except Exception as e:
            print(f"Error setting up Left Eye (D7/Pin26): {e}")
            raise

        # Setup right eye
        try:
            self.right_eye = digitalio.DigitalInOut(RIGHT_EYE_PIN)
            self.right_eye.direction = digitalio.Direction.OUTPUT
            self.right_eye.value = True # Initial state HIGH (Open)
        except Exception as e:
            print(f"Error setting up Right Eye (D6/Pin31): {e}")
            raise

        self.blink_duration = blink_duration
        self.min_interval = min_interval
        self.max_interval = max_interval
        self.is_blinking = True

        self._stop_event = Event()
        self._thread = Thread(target=self.run, daemon=True)
        self._thread.start()

    def toggle_blinking(self):
        self.is_blinking = not self.is_blinking
        if not self.is_blinking:
            self._set_eyes(False)

    def _set_eyes(self, state):
        # Uses bools. True = ON/HIGH, False = OFF/LOW
        self.left_eye.value = state
        self.right_eye.value = state

    def run(self):
        try:
            while not self._stop_event.is_set():
                # Blink logic: Close eyes (False), wait, Open (True), wait
                # Remove to reduce console spam if needed
                # print("Eyes blinking!")

                # Only execute the blink if the flag is True
                if self.is_blinking:
                    self._set_eyes(False)
                    time.sleep(self.blink_duration)
                    self._set_eyes(True)
                
                next_blink = random.uniform(self.min_interval, self.max_interval)
                
                # Wait for the next blink, or stop immediately if stop_event is set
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
        
        # Release the pins so other programs (or the OS) can use them
        self.left_eye.deinit()
        self.right_eye.deinit()

if __name__ == "__main__":
    # Note: Adafruit Blinka can sometimes run without root if udev rules are set,
    # but on Jetson, sudo is usually still required for hardware access.
    try:
        eyes = Eyes()
        print("Eyes running. Press Ctrl+C to stop.")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        if 'eyes' in locals():
            eyes.stop()