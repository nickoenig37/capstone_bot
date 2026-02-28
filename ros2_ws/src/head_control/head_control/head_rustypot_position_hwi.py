import time

import numpy as np
import rustypot


class HeadHWI:
    """Hardware interface for the 4 head servos only.

    Simplified version of the full-body HWI from
    ``waddle/robot_components/rustypot_position_hwi.py``, scoped to only
    the head joints so it can run independently of the walking controller.

    All positions are in **radians** (rustypot handles raw conversion).
    """

    def __init__(self, usb_port: str = "/dev/ttyACM0", baudrate: int = 1_000_000):

        # Only head joints — IDs match the full-body HWI
        self.joints = {
            "neck_pitch": 30,
            "head_pitch": 31,
            "head_yaw":   32,
            "head_roll":  33,
        }

        self.zero_pos = {name: 0.0 for name in self.joints}

        self.kps = np.ones(len(self.joints)) * 32   # default kp (same as full HWI)
        self.kds = np.ones(len(self.joints)) * 0     # default kd
        self.low_torque_kps = np.ones(len(self.joints)) * 2

        self.io = rustypot.feetech(usb_port, baudrate)

    # ----- PID gains -----
    def set_kps(self, kps):
        self.kps = kps
        self.io.set_kps(list(self.joints.values()), self.kps)

    def set_kds(self, kds):
        self.kds = kds
        self.io.set_kds(list(self.joints.values()), self.kds)

    def set_kp(self, id, kp):
        self.io.set_kps([id], [kp])

    # ----- Turn on / off -----
    def turn_on(self):
        """Gently enable head servos: low torque → center → full torque."""
        self.io.set_kps(list(self.joints.values()), self.low_torque_kps)
        time.sleep(0.5)

        self.set_position_all(self.zero_pos)
        time.sleep(1.0)

        self.io.set_kps(list(self.joints.values()), self.kps)

    def turn_off(self):
        self.io.disable_torque(list(self.joints.values()))

    # ----- Position commands (radians) -----
    def set_position(self, joint_name, pos):
        """Set a single joint to ``pos`` radians."""
        id = self.joints[joint_name]
        self.io.write_goal_position([id], [pos])

    def set_position_all(self, joints_positions):
        """Set all head joints from a {name: radians} dict."""
        ordered_positions = [
            joints_positions.get(name, 0.0)
            for name in self.joints
        ]
        self.io.write_goal_position(
            list(self.joints.values()), ordered_positions
        )

    # ----- Position feedback (radians) -----
    def get_present_positions(self):
        """Returns current positions in radians as a numpy array."""
        try:
            present_positions = self.io.read_present_position(
                list(self.joints.values())
            )
        except Exception as e:
            print(e)
            return None

        return np.array(np.around(present_positions, 3))

    def get_present_positions_dict(self):
        """Returns current positions as a {name: radians} dict."""
        positions = self.get_present_positions()
        if positions is None:
            return None
        return dict(zip(self.joints.keys(), positions))
