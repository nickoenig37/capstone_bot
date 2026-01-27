from robot_components.rustypot_position_hwi import HWI
from robot_components.duck_config import DuckConfig
import time

duck_config = DuckConfig()

hwi = HWI(duck_config)
hwi.turn_on()
time.sleep(1)