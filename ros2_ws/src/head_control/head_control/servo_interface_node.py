#!/usr/bin/env python3
"""
Servo Interface Node — Low‑level head‑servo driver for the Waddle robot.

Wraps ``HeadHWI`` (a head‑only version of rustypot_position_hwi.py) in a
ROS 2 node, exposing JointState topics for commands and feedback.

Only the four head servos are controlled:

    +--------------+----+
    | Joint        | ID |
    +--------------+----+
    | neck_pitch   | 30 |
    | head_pitch   | 31 |
    | head_yaw     | 32 |
    | head_roll    | 33 |
    +--------------+----+

Subscribed Topics
-----------------
/head/joint_commands  (sensor_msgs/JointState)
    Target positions in **radians**.  Only entries whose ``name`` matches
    a known head joint are acted on.

Published Topics
----------------
/head/joint_states  (sensor_msgs/JointState)
    Current servo positions in **radians** (read at ``feedback_rate`` Hz).

Parameters
----------
serial_port    : str   — Serial device (default ``/dev/ttyACM0``)
baudrate       : int   — Baud rate (default ``1 000 000``)
servo_kp       : int   — Proportional gain (default ``32``, same as HWI)
servo_kd       : int   — Derivative gain (default ``0``, same as HWI)
feedback_rate  : float — How often to read back positions (default ``20.0`` Hz)
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState
import time

from head_control.head_rustypot_position_hwi import HeadHWI


class ServoInterfaceNode(Node):
    """ROS 2 wrapper around HeadHWI for the four head servos."""

    # ---- Mechanical limits in **radians** (from xbox_controller.py) ----
    JOINT_LIMITS_RAD: dict[str, tuple[float, float]] = {
        'neck_pitch': (-0.784, 0.436),
        'head_pitch': (-0.78,  0.30),
        'head_yaw':   (-1.257, 1.257),
        'head_roll':  (-0.50,  0.50),
    }

    def __init__(self) -> None:
        super().__init__('servo_interface_node')

        # ---- Declare parameters ----
        self.declare_parameter('serial_port', '/dev/ttyACM0')
        self.declare_parameter('baudrate', 1_000_000)
        self.declare_parameter('servo_kp', 32)
        self.declare_parameter('servo_kd', 0)
        self.declare_parameter('feedback_rate', 20.0)
        self.declare_parameter('shutdown_return_duration_sec', 4.0)
        self.declare_parameter('shutdown_return_rate_hz', 25.0)

        serial_port = self.get_parameter('serial_port').value
        baudrate = self.get_parameter('baudrate').value
        servo_kp = self.get_parameter('servo_kp').value
        servo_kd = self.get_parameter('servo_kd').value
        feedback_rate = self.get_parameter('feedback_rate').value
        self.shutdown_return_duration_sec = float(
            self.get_parameter('shutdown_return_duration_sec').value)
        self.shutdown_return_rate_hz = float(
            self.get_parameter('shutdown_return_rate_hz').value)

        # ---- Create HeadHWI (same pattern as walk.py creating HWI) ----
        self.get_logger().info(
            f'Opening HeadHWI on {serial_port} @ {baudrate} …')
        try:
            self.hwi = HeadHWI(usb_port=serial_port, baudrate=baudrate)
        except Exception as exc:
            self.get_logger().error(f'HeadHWI init failed: {exc}')
            raise RuntimeError(f'HeadHWI init failed: {exc}') from exc

        # ---- Set PID gains ----
        import numpy as np
        self.hwi.kps = np.ones(len(self.hwi.joints)) * servo_kp
        self.hwi.kds = np.ones(len(self.hwi.joints)) * servo_kd
        self.hwi.set_kps(self.hwi.kps)
        self.hwi.set_kds(self.hwi.kds)
        self.get_logger().info(
            f'Head servo PID: kp={servo_kp}, kd={servo_kd}')

        # ---- Gently enable servos ----
        self.get_logger().info('Enabling head servos (turn_on) …')
        self.hwi.turn_on()
        self.get_logger().info('Head servos ready')

        # ---- Track last commanded positions for fallback ----
        self._last_cmd_rad: dict[str, float] = {
            name: 0.0 for name in self.hwi.joints}

        # ---- Subscriber — joint commands from the head controller ----
        self.create_subscription(
            JointState, '/head/joint_commands',
            self._joint_command_cb, 10)

        # ---- Publisher — current servo positions (feedback) ----
        self.joint_state_pub = self.create_publisher(
            JointState, '/head/joint_states', 10)

        # ---- Feedback timer ----
        self.create_timer(1.0 / feedback_rate, self._publish_joint_states)

        self.get_logger().info('Servo interface node ready')

    def _smooth_return_to_center(self) -> None:
        """Ramp all head joints to 0 over a configured duration."""
        duration = max(0.0, self.shutdown_return_duration_sec)
        rate_hz = max(1.0, self.shutdown_return_rate_hz)

        if duration <= 0.0:
            self.hwi.set_position_all(self.hwi.zero_pos)
            return

        start = self.hwi.get_present_positions_dict()
        if start is None:
            start = self._last_cmd_rad.copy()

        joint_names = list(self.hwi.joints.keys())
        steps = max(1, int(duration * rate_hz))
        dt = 1.0 / rate_hz

        for i in range(1, steps + 1):
            alpha = float(i) / float(steps)
            cmd = {}
            for name in joint_names:
                s = float(start.get(name, 0.0))
                cmd[name] = s * (1.0 - alpha)

            self.hwi.set_position_all(cmd)
            time.sleep(dt)

    # ==================================================================
    #  Command callback
    # ==================================================================
    def _joint_command_cb(self, msg: JointState) -> None:
        """Write target positions to the physical servos via HeadHWI."""
        for name, position_rad in zip(msg.name, msg.position):
            if name not in self.hwi.joints:
                continue

            # Clamp to joint limits (radians)
            lo, hi = self.JOINT_LIMITS_RAD[name]
            clamped = max(lo, min(hi, float(position_rad)))

            try:
                self.hwi.set_position(name, clamped)
                self._last_cmd_rad[name] = clamped
            except Exception as exc:
                self.get_logger().warning(
                    f'Write failed {name}: {exc}',
                    throttle_duration_sec=2.0)

    # ==================================================================
    #  Feedback publisher
    # ==================================================================
    def _publish_joint_states(self) -> None:
        """Read current positions from servos and publish as JointState."""
        names = list(self.hwi.joints.keys())
        pos_dict = self.hwi.get_present_positions_dict()

        if pos_dict is not None:
            positions = [float(pos_dict[n]) for n in names]
        else:
            # Fallback to last commanded positions
            positions = [self._last_cmd_rad[n] for n in names]

        msg = JointState()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.name = names
        msg.position = positions
        self.joint_state_pub.publish(msg)

    # ==================================================================
    #  Cleanup
    # ==================================================================
    def destroy_node(self) -> None:
        self.get_logger().info('Shutting down servo interface …')
        # Return head to center
        try:
            self._smooth_return_to_center()
        except Exception:
            pass
        time.sleep(0.2)
        # Disable torque so head goes limp
        try:
            self.hwi.turn_off()
        except Exception:
            pass
        super().destroy_node()


# ======================================================================
#  Entry point
# ======================================================================
def main(args=None):
    rclpy.init(args=args)
    node = ServoInterfaceNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
