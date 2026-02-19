"""
This file zeros each servo at a time with a delay of 1 second
"""

import time

from pypot.feetech import FeetechSTS3215IO

def zero_servos():
    joints = {
        "left_hip_yaw": 20,
        "left_hip_roll": 21,
        "left_hip_pitch": 22,
        "left_knee": 23,
        "left_ankle": 24,
        "neck_pitch": 30,
        "head_pitch": 31,
        "head_yaw": 32,
        "head_roll": 33,
        "right_hip_yaw": 10,
        "right_hip_roll": 11,
        "right_hip_pitch": 12,
        "right_knee": 13,
        "right_ankle": 14,
    }

    # In units of degrees, not rads
    offsets = {
        "left_hip_yaw": 0,
        "left_hip_roll": 0,
        "left_hip_pitch": 1.8,
        "left_knee": -0.31,
        "left_ankle": -3.56,
        "neck_pitch": 0,
        "head_pitch": 0,
        "head_yaw": 0,
        "head_roll": 0,
        "right_hip_yaw": 0,
        "right_hip_roll": 0,
        "right_hip_pitch": 3.74,
        "right_knee": -4.88,
        "right_ankle": 1.98,
    }

    joints_inv = {v: k for k, v in joints.items()}

    ids = list(joints.values())
    io = FeetechSTS3215IO("/dev/ttyACM0")

    for current_id in ids:
        print(f"Configuring {joints_inv[current_id]} (ID {current_id})")
        
        io.set_lock({current_id: 0})
        # io.set_mode({current_id: 0})
        io.set_maximum_acceleration({current_id: 0})

        # Sets the acceleration to be a soft ramp up
        io.set_acceleration({current_id: 50})

        # Sets the speed. Something like 200 is really slow and takes steps. Something like 1000 is medium speed which moves carefully
        io.set_goal_speed({current_id: 1000}) 

        io.set_P_coefficient({current_id: 32})
        io.set_I_coefficient({current_id: 0})
        io.set_D_coefficient({current_id: 0})

        io.set_lock({current_id: 1})
        time.sleep(1)

        # print id of motor and its current position, and set it to 0
        current_position = io.get_present_position([current_id])[0]
        print(f"Current position: {current_position} degrees")
        io.set_goal_position({current_id: offsets[joints_inv[current_id]]})

if __name__ == "__main__":
    zero_servos()