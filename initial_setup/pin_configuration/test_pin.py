import Jetson.GPIO as GPIO
import os
import time

def main():
    if os.geteuid() != 0:
        raise PermissionError("Root permissions are required to run this script.")

    GPIO.setmode(GPIO.BOARD)

    output_pin = 15
    mode = GPIO.IN

    if mode == GPIO.OUT:
        GPIO.setup(output_pin, GPIO.OUT, initial=GPIO.HIGH)

        curr_value = GPIO.HIGH
        try:
            while True:
                time.sleep(1)
                # Toggle the output every second
                print("Outputting {} to pin {}".format(curr_value, output_pin))
                GPIO.output(output_pin, curr_value)
                curr_value ^= GPIO.HIGH
        finally:
            GPIO.cleanup()
    elif mode == GPIO.IN:
        GPIO.setup(output_pin, GPIO.IN)

        try:
            while True:
                time.sleep(1)
                input_value = GPIO.input(output_pin)
                print("Read value {} from pin {}".format(input_value, output_pin))
        finally:
            GPIO.cleanup()

if __name__ == '__main__':
    main()