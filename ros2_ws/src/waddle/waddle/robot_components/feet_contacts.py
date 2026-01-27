import board
import digitalio
import time

# Pin definitions, mapping to the physical board numbering using GPIO.BOARD mode
LEFT_FOOT_PIN = board.D22  # Input pin for the left foot contact sensor, reading high when contact is made. Pin D22 is mapped to physical pin 15
RIGHT_FOOT_PIN = board.D5  # Input pin for the right foot contact sensor, reading high when contact is made. Pin D5 is mapped to physical pin 29

class FeetContacts:
    def __init__(self):
        # Setup left foot
        try:
            self.left_foot = digitalio.DigitalInOut(LEFT_FOOT_PIN)
            self.left_foot.direction = digitalio.Direction.INPUT
            self.left_foot.pull = digitalio.Pull.UP
        except Exception as e:
            print(f"Error setting up left foot contact (pin 15): {e}")
            raise

        # Setup right foot
        try:
            self.right_foot = digitalio.DigitalInOut(RIGHT_FOOT_PIN)
            self.right_foot.direction = digitalio.Direction.INPUT
            self.right_foot.pull = digitalio.Pull.UP
        except Exception as e:
            print(f"Error setting up Right Foot (pin 29): {e}")
            raise

    def get(self):
        left = self.left_foot.value
        right = self.right_foot.value
        return [left, right]

    def stop(self):
        self.left_foot.deinit()
        self.right_foot.deinit()

# Main function to run if this script is run separately from walk.py for testing
def main():
    feet = FeetContacts()

    print("Monitoring Foot Contacts...")
    print("Press Ctrl+C to exit.")
    try:
        while True:
            status = feet.get()
            print(f"Left: {'ON ' if status[0] else 'OFF'} | Right: {'ON ' if status[1] else 'OFF'}")
            time.sleep(0.1)
    finally:
        feet.stop()

if __name__ == "__main__":
    main()