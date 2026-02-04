# Add parent directory to path
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../')))

from robot_components.rustypot_position_hwi import HWI
from robot_components.duck_config import DuckConfig
import time

duck_config = DuckConfig("../config/duck_config/duck_config.json")

hwi = HWI(duck_config)
hwi.turn_on()
time.sleep(1)