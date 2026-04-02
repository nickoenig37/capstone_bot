"""
This file tests each servo by moving them to a desired position.
- First, the servo controller board must be connected to the nano, a power supply, and the rest of the servos
- Second, provide an absolute angle for each servo to move to. The range is from -180 to 180 degrees
"""

import argparse
import math
import time

from pypot.feetech import FeetechSTS3215IO

def set_servo_positions(use_radians=False):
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

        # print id of motor and its current position
        current_position = io.get_present_position([current_id])[0]
        current_position_radians = current_position * 3.141592653589793 / 180
        print(f"Current position: {current_position} degrees -> {current_position_radians} radians")

        if use_radians:
            user_input = input(
                f"Enter target (-pi to pi) radians for {joints_inv[current_id]}'s position. Invalid entries will skip the dof:"
            )
        else:
            user_input = input(
                f"Enter target (-180 to 180) degrees for {joints_inv[current_id]}'s position. Invalid entries will skip the dof:"
            )

        if user_input.strip():
            try:
                # Convert to float and make sure it is in the correct range
                val = float(user_input)
                if use_radians:
                    if -math.pi <= val <= math.pi:
                        target_angle = math.degrees(val)
                    else:
                        print(f"Skipping: {val} is out of bounds (-pi to pi radians).")
                        continue
                else:
                    if -180 <= val <= 180:
                        target_angle = val
                    else:
                        print(f"Skipping: {val} is out of bounds (-180 to 180 degrees).")
                        continue
            except ValueError:
                print(f"Skipping: '{user_input}' is not a valid number.")
                continue
        else:
            continue

        # If we got here, target_angle is valid (either default or user-validated)
        print(f"Moving {joints_inv[current_id]} to {target_angle} degrees...")
        io.set_goal_position({current_id: target_angle})

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--rad",
        action="store_true",
        help="Read desired target positions in radians (-pi to pi) instead of degrees (-180 to 180).",
    )
    args = parser.parse_args()
    set_servo_positions(use_radians=args.rad)