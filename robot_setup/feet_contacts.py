import Jetson.GPIO as GPIO
import os
import time
from pin_configuration.check_pins import verify_pin_mode

# Pin definitions, mapping to the physical board numbering using GPIO.BOARD mode
LEFT_FOOT_PIN = 15    # Input pin for the left foot contact sensor, reading high when contact is made
RIGHT_FOOT_PIN = 29   # Input pin for the right foot contact sensor, reading high when contact is made

class FeetContacts:
    def __init__(self):
        # Setup GPIO board mode
        GPIO.setmode(GPIO.BOARD)

        # Verify pin modes to ensure they are set correctly in hardware, before setting them up
        verify_pin_mode(LEFT_FOOT_PIN, GPIO.IN, GPIO.getmode())
        verify_pin_mode(RIGHT_FOOT_PIN, GPIO.IN, GPIO.getmode())
        
        # Setup input pins for foot contact sensors
        GPIO.setup(LEFT_FOOT_PIN, GPIO.IN)
        GPIO.setup(RIGHT_FOOT_PIN, GPIO.IN)
    
    def get(self):        
        left = GPIO.input(LEFT_FOOT_PIN)
        right = GPIO.input(RIGHT_FOOT_PIN)
        return [bool(left), bool(right)]

    def stop(self):
        GPIO.cleanup()

def main():
    if os.geteuid() != 0:
        raise PermissionError("Root permissions are required to run this script.")

    feet_contacts = FeetContacts()
    try:
        print("Monitoring Foot Contacts...")
        print("Press Ctrl+C to exit.")

        while True:
            status = feet_contacts.get()
            print(f"Left: {'ON ' if status[0] else 'OFF'} | Right: {'ON ' if status[1] else 'OFF'}")
            time.sleep(0.05)
    
    except KeyboardInterrupt:
        print("\nExiting...")
        
    finally:
        feet_contacts.stop()

if __name__ == "__main__":
    main()