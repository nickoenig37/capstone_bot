from __future__ import annotations

import os
import time

import numpy as np
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool, String

from waddle.robot_components.duck_config import DuckConfig
from waddle.robot_components.rustypot_position_hwi import HWI


class ServoHubNode(Node):
    """Single hardware owner for the Feetech bus.

    This node merges body walking commands and head-tracking commands, then
    writes one combined joint target set to the serial bus.
    """

    def __init__(self) -> None:
        super().__init__('servo_hub_node')

        self.declare_parameter('serial_port', '/dev/ttyACM0')
        self.declare_parameter('baudrate', 1_000_000)
        self.declare_parameter(
            'duck_config_path',
            '/home/waddle/capstone_bot/ros2_ws/src/waddle/waddle/config/duck_config/duck_config.json',
        )
        self.declare_parameter('feedback_rate', 20.0)
        self.declare_parameter('mode_transition_duration_sec', 1.2)
        self.declare_parameter('head_track_joints', ['neck_pitch', 'head_yaw'])
        self.declare_parameter('head_walk_joints', ['neck_pitch', 'head_pitch', 'head_yaw', 'head_roll'])

        serial_port = self.get_parameter('serial_port').value
        baudrate = int(self.get_parameter('baudrate').value)
        duck_config_path = self.get_parameter('duck_config_path').value
        feedback_rate = float(self.get_parameter('feedback_rate').value)
        self.mode_transition_duration_sec = float(self.get_parameter('mode_transition_duration_sec').value)
        self.head_track_joints = list(self.get_parameter('head_track_joints').value)
        self.head_walk_joints = list(self.get_parameter('head_walk_joints').value)

        if not os.path.exists(duck_config_path):
            self.get_logger().warn(
                f'Duck config path does not exist: {duck_config_path}. '
                'Falling back to default values.',
            )

        duck_config = DuckConfig(config_json_path=duck_config_path, ignore_default=True)
        self.hwi = HWI(duck_config, serial_port)
        self.get_logger().info('Enabling servos with the full-body HWI')
        self.hwi.turn_on()

        self._joint_names = list(self.hwi.joints.keys())
        self._head_joint_names = ['neck_pitch', 'head_pitch', 'head_yaw', 'head_roll']
        self._body_joint_names = [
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

        self._latest_body_commands = {
            name: self.hwi.init_pos[name] for name in self._body_joint_names
        }
        self._latest_walk_commands = {
            name: self.hwi.init_pos[name] for name in self._joint_names
        }
        self._latest_head_commands = {
            name: self.hwi.init_pos[name] for name in self._head_joint_names
        }
        self._latest_robot_feedback = {
            name: self.hwi.init_pos[name] for name in self._joint_names
        }
        self._transition_start_time = None
        self._transition_start_command = None
        self._transition_target_mode = 'walk'
        self._last_merged_command = {
            name: self.hwi.init_pos[name] for name in self._joint_names
        }
        self._walk_head_mode = 'walk'
        self._walk_emote_active = False

        self.walk_command_sub = self.create_subscription(
            JointState, '/walk/joint_commands', self._walk_command_cb, 10)
        self.walk_mode_sub = self.create_subscription(
            String, '/walk/head_mode', self._walk_mode_cb, 10)
        self.walk_emote_sub = self.create_subscription(
            Bool, '/walk/emote_active', self._walk_emote_cb, 10)
        self.head_command_sub = self.create_subscription(
            JointState, '/head/joint_commands', self._head_command_cb, 10)

        self.robot_joint_state_pub = self.create_publisher(
            JointState, '/robot/joint_states', 10)
        self.head_joint_state_pub = self.create_publisher(
            JointState, '/head/joint_states', 10)

        self.create_timer(1.0 / feedback_rate, self._update_and_publish)

        self.get_logger().info(
            f'Servo hub started on {serial_port} @ {baudrate}. '
            'This node is the only process that should touch the serial bus.')

    def _walk_command_cb(self, msg: JointState) -> None:
        for name, position in zip(msg.name, msg.position):
            if name in self._latest_walk_commands:
                self._latest_walk_commands[name] = float(position)

    def _walk_mode_cb(self, msg: String) -> None:
        mode = msg.data.strip().lower()
        if mode in ('walk', 'track'):
            previous_mode = self._walk_head_mode
            if mode != previous_mode:
                self._transition_start_time = time.monotonic()
                self._transition_start_command = self._snapshot_current_command()
                self._transition_target_mode = mode
            self._walk_head_mode = mode

    def _walk_emote_cb(self, msg: Bool) -> None:
        self._walk_emote_active = bool(msg.data)

    def _head_command_cb(self, msg: JointState) -> None:
        for name, position in zip(msg.name, msg.position):
            if name in self._latest_head_commands:
                self._latest_head_commands[name] = float(position)

    def _snapshot_current_command(self) -> dict[str, float]:
        if self._latest_robot_feedback:
            return dict(self._latest_robot_feedback)

        if self._last_merged_command:
            return dict(self._last_merged_command)

        return {name: self.hwi.init_pos[name] for name in self._joint_names}

    def _turn_on_pose(self) -> dict[str, float]:
        return {name: self.hwi.init_pos[name] for name in self._joint_names}

    @staticmethod
    def _blend(start: float, end: float, alpha: float) -> float:
        return start + (end - start) * alpha

    def _transition_alpha(self) -> float | None:
        if self._transition_start_time is None:
            return None

        duration = max(0.0, self.mode_transition_duration_sec)
        if duration <= 0.0:
            return 1.0

        alpha = (time.monotonic() - self._transition_start_time) / duration
        if alpha >= 1.0:
            self._transition_start_time = None
            self._transition_start_command = None
            self._transition_target_mode = self._walk_head_mode
            return 1.0

        return max(0.0, alpha)

    def _merged_command(self) -> dict[str, float]:
        if self._walk_head_mode == 'track':
            target = self._turn_on_pose()
            for joint_name in self.head_track_joints:
                if joint_name in self._latest_head_commands:
                    target[joint_name] = self._latest_head_commands[joint_name]
        else:
            target = dict(self._latest_walk_commands)

        alpha = self._transition_alpha()
        if alpha is None or self._transition_start_command is None:
            merged = dict(target)
        else:
            merged = {}
            for joint_name in self._joint_names:
                start_value = self._transition_start_command.get(joint_name, self.hwi.init_pos[joint_name])
                end_value = target.get(joint_name, self.hwi.init_pos[joint_name])
                merged[joint_name] = self._blend(start_value, end_value, alpha)

        if self._walk_emote_active:
            return merged

        return merged

    def _update_and_publish(self) -> None:
        merged = self._merged_command()
        self._last_merged_command = dict(merged)

        try:
            self.hwi.set_position_all(merged)
        except Exception as exc:
            self.get_logger().warning(f'Failed to write merged joint command: {exc}')

        positions = self.hwi.get_present_positions()
        velocities = self.hwi.get_present_velocities()

        if positions is not None:
            self._latest_robot_feedback = {
                name: float(position)
                for name, position in zip(self._joint_names, positions)
            }

        if positions is None:
            positions = np.array([merged[name] for name in self._joint_names], dtype=float)

        if velocities is None:
            velocities = np.zeros(len(self._joint_names), dtype=float)

        robot_msg = JointState()
        robot_msg.header.stamp = self.get_clock().now().to_msg()
        robot_msg.name = self._joint_names
        robot_msg.position = [float(value) for value in positions]
        robot_msg.velocity = [float(value) for value in velocities]
        self.robot_joint_state_pub.publish(robot_msg)

        head_msg = JointState()
        head_msg.header.stamp = robot_msg.header.stamp
        head_msg.name = self._head_joint_names
        head_msg.position = [
            float(positions[self._joint_names.index(name)])
            for name in self._head_joint_names
        ]
        head_msg.velocity = [
            float(velocities[self._joint_names.index(name)])
            for name in self._head_joint_names
        ]
        self.head_joint_state_pub.publish(head_msg)

    def destroy_node(self):
        self.get_logger().info('Shutting down servo hub')
        try:
            self.hwi.set_position_all(self._last_merged_command)
        except Exception:
            pass
        self.get_logger().info('Leaving servo torque enabled so the robot holds position')
        return super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = ServoHubNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()