# Add parent directory to path
import os
import sys
import time

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../")))

from robot_components.duck_config import DuckConfig
from robot_components.rustypot_position_hwi import HWI


def free_only_selected_servos(selected_joints=("left_hip_pitch", "right_hip_pitch")):
    duck_config = DuckConfig("../config/duck_config/duck_config.json")
    hwi = HWI(duck_config)

    missing_joints = [joint for joint in selected_joints if joint not in hwi.joints]
    if missing_joints:
        raise ValueError(f"Unknown joints: {missing_joints}")

    selected_ids = [hwi.joints[joint] for joint in selected_joints]

    print("======")
    print("This will hold all joints, then disable torque only on selected joints:")
    for joint in selected_joints:
        print(f"- {joint} (ID {hwi.joints[joint]})")
    print("======")
    input("Press Enter to continue, or Ctrl+C to abort...")

    present_positions = hwi.get_present_positions()
    if present_positions is None:
        raise RuntimeError("Could not read present positions from servos")

    present_positions_by_joint = {
        joint_name: float(position)
        for joint_name, position in zip(hwi.joints.keys(), present_positions)
    }

    hwi.io.enable_torque(list(hwi.joints.values()))
    hwi.set_position_all(present_positions_by_joint)
    hwi.io.disable_torque(selected_ids)

    print("Only selected servos are torque-disabled (free to move):")
    for joint_name in selected_joints:
        print(f"- {joint_name} (ID {hwi.joints[joint_name]})")
    print("All other servos are enabled and holding their current position.")
    print("Press Ctrl+C to turn all servos off and exit.")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nKeyboardInterrupt received. Turning all servos off.")
        hwi.turn_off()


if __name__ == "__main__":
    free_only_selected_servos()
