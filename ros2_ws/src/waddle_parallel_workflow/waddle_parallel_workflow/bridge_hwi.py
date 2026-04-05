from __future__ import annotations

import time
from typing import Optional

import numpy as np
from sensor_msgs.msg import JointState


_ACTIVE_NODE = None


def bind_node(node) -> None:
    global _ACTIVE_NODE
    _ACTIVE_NODE = node


class ROSBridgeHWI:
    """Walk HWI proxy that publishes body commands and reads shared joint state.

    The walking policy keeps its original interface, but the actual serial bus
    is owned by the servo hub node. This proxy only publishes body joint
    commands and reads the merged joint state topic.
    """

    def __init__(self, duck_config=None, usb_port: str = "/dev/ttyACM0"):
        if _ACTIVE_NODE is None:
            raise RuntimeError('ROSBridgeHWI requires bind_node(node) before use')

        self.node = _ACTIVE_NODE
        self.duck_config = duck_config
        self.usb_port = usb_port

        self.joints = {
            'left_hip_yaw': 20,
            'left_hip_roll': 21,
            'left_hip_pitch': 22,
            'left_knee': 23,
            'left_ankle': 24,
            'neck_pitch': 30,
            'head_pitch': 31,
            'head_yaw': 32,
            'head_roll': 33,
            'right_hip_yaw': 10,
            'right_hip_roll': 11,
            'right_hip_pitch': 12,
            'right_knee': 13,
            'right_ankle': 14,
        }

        self.zero_pos = {name: 0.0 for name in self.joints}
        self.init_pos = {
            'left_hip_yaw': 0.002,
            'left_hip_roll': 0.053,
            'left_hip_pitch': -0.63,
            'left_knee': 1.368,
            'left_ankle': -0.784,
            'neck_pitch': 0.0,
            'head_pitch': 0.0,
            'head_yaw': 0.0,
            'head_roll': 0.0,
            'right_hip_yaw': -0.003,
            'right_hip_roll': -0.065,
            'right_hip_pitch': 0.635,
            'right_knee': 1.379,
            'right_ankle': -0.796,
        }
        self.joints_offsets = {name: 0.0 for name in self.joints}

        self.kps = np.ones(len(self.joints)) * 32
        self.kds = np.ones(len(self.joints)) * 0
        self.low_torque_kps = np.ones(len(self.joints)) * 2

        self._joint_order = list(self.joints.keys())
        self._body_joint_order = [
            'left_hip_yaw',
            'left_hip_roll',
            'left_hip_pitch',
            'left_knee',
            'left_ankle',
            'right_hip_yaw',
            'right_hip_roll',
            'right_hip_pitch',
            'right_knee',
            'right_ankle',
        ]

        self._last_positions = np.array(
            [self.init_pos[name] for name in self._joint_order],
            dtype=float,
        )
        self._last_velocities = np.zeros(len(self._joint_order), dtype=float)
        self._last_feedback_time: Optional[float] = None
        self._cached_state = {name: self.init_pos[name] for name in self._joint_order}
        self._cached_command = {name: self.init_pos[name] for name in self._joint_order}

        self.walk_command_pub = self.node.create_publisher(
            JointState, '/walk/joint_commands', 10)
        self.walk_body_command_pub = self.node.create_publisher(
            JointState, '/walk/body_joint_commands', 10)
        self.walk_head_command_pub = self.node.create_publisher(
            JointState, '/walk/head_joint_commands', 10)
        self.state_sub = self.node.create_subscription(
            JointState, '/robot/joint_states', self._joint_state_cb, 10)

    def _joint_state_cb(self, msg: JointState) -> None:
        now = time.monotonic()
        name_to_position = dict(zip(msg.name, msg.position))
        name_to_velocity = dict(zip(msg.name, msg.velocity)) if msg.velocity else {}

        updated_positions = []
        updated_velocities = []

        for index, joint_name in enumerate(self._joint_order):
            position = float(name_to_position.get(joint_name, self._cached_state[joint_name]))
            if joint_name in name_to_position:
                self._cached_state[joint_name] = position

            updated_positions.append(self._cached_state[joint_name])

            if joint_name in name_to_velocity:
                updated_velocities.append(float(name_to_velocity[joint_name]))
            elif self._last_feedback_time is not None:
                previous = float(self._last_positions[index])
                dt = max(now - self._last_feedback_time, 1e-6)
                updated_velocities.append((position - previous) / dt)
            else:
                updated_velocities.append(0.0)

        self._last_positions = np.array(updated_positions, dtype=float)
        self._last_velocities = np.array(updated_velocities, dtype=float)
        self._last_feedback_time = now

    def set_kps(self, kps):
        self.kps = np.asarray(kps, dtype=float)

    def set_kds(self, kds):
        self.kds = np.asarray(kds, dtype=float)

    def set_kp(self, id, kp):
        return None

    def turn_on(self):
        self.node.get_logger().info('ROSBridgeHWI enabled - body walk is publishing ROS commands')

    def turn_off(self):
        self.node.get_logger().info('ROSBridgeHWI disabled')

    def set_position(self, joint_name, pos):
        if joint_name not in self._joint_order:
            return
        command = self._cached_command.copy()
        command[joint_name] = float(pos)
        self.set_position_all(command)

    def set_position_all(self, joints_positions):
        for name in self._joint_order:
            if name in joints_positions:
                self._cached_command[name] = float(joints_positions[name])

        msg = JointState()
        msg.header.stamp = self.node.get_clock().now().to_msg()
        msg.name = list(self._joint_order)
        msg.position = [
            float(self._cached_command.get(name, self.init_pos[name]))
            + float(self.joints_offsets.get(name, 0.0))
            for name in self._joint_order
        ]
        self.walk_command_pub.publish(msg)

        body_msg = JointState()
        body_msg.header.stamp = msg.header.stamp
        body_msg.name = list(self._body_joint_order)
        body_msg.position = [
            float(self._cached_command.get(name, self.init_pos[name]))
            + float(self.joints_offsets.get(name, 0.0))
            for name in self._body_joint_order
        ]
        self.walk_body_command_pub.publish(body_msg)

        head_msg = JointState()
        head_msg.header.stamp = msg.header.stamp
        head_msg.name = [
            'neck_pitch',
            'head_pitch',
            'head_yaw',
            'head_roll',
        ]
        head_msg.position = [
            float(self._cached_command.get(name, self.init_pos[name]))
            + float(self.joints_offsets.get(name, 0.0))
            for name in head_msg.name
        ]
        self.walk_head_command_pub.publish(head_msg)

    def get_present_positions(self, ignore=[]):
        values = [
            float(position)
            for joint_name, position in zip(self._joint_order, self._last_positions)
            if joint_name not in ignore
        ]
        return np.array(np.around(values, 3))

    def get_present_velocities(self, rad_s=True, ignore=[]):
        values = [
            float(velocity)
            for joint_name, velocity in zip(self._joint_order, self._last_velocities)
            if joint_name not in ignore
        ]
        return np.array(np.around(values, 3))