import board
import digitalio
import time

# Pin definitions, mapping to the physical board numbering using GPIO.BOARD mode
PROJECTOR_GPIO = board.D4 # Output pin for the projector, outputting high/low based on what is provided. Pin D4 is mapped to physical pin 7


class Projector:
    def __init__(self):
        self.project = digitalio.DigitalInOut(PROJECTOR_GPIO)
        self.project.direction = digitalio.Direction.OUTPUT
        self.project.value = False  # Start with the projector off
        self.on = False

    def set_projector(self, state: bool):
        self.on = state
        self.project.value = self.on

    def switch(self):
        self.on = not self.on

        self.project.value = self.on

    def stop(self):
        self.project.value = False
        self.project.deinit()


if __name__ == "__main__":
    p = Projector()
    try:
        while True:
            p.switch()
            time.sleep(1)
    finally:
        p.stop()
