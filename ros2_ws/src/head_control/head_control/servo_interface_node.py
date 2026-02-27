#!/usr/bin/env python3
"""
Servo Interface Node — Low‑level head‑servo driver for the Waddle robot.

Translates ``sensor_msgs/JointState`` commands (radians) into Feetech
STS3215 servo writes (degrees) via **pypot**, and publishes feedback.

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
serial_port           : str   — Serial device (default ``/dev/ttyACM0``)
baudrate              : int   — Baud rate (default ``1 000 000``)
servo_acceleration    : int   — Ramp‑up acceleration (default ``50``)
servo_goal_speed      : int   — Movement speed (default ``1000``)
servo_kp              : int   — Proportional gain written to EEPROM (default ``32``)
feedback_rate         : float — How often to read back positions (default ``20.0`` Hz)
"""

import math

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import JointState

from pypot.feetech import FeetechSTS3215IO


class ServoInterfaceNode(Node):
    """Low‑level ROS 2 node that reads/writes the four head servos."""

    # ---- Joint name → servo ID (must match physical wiring) ----
    SERVO_MAP: dict[str, int] = {
        'neck_pitch': 30,
        'head_pitch': 31,
        'head_yaw':   32,
        'head_roll':  33,
    }

    # ---- Mechanical limits in **degrees** (from URDF / Xbox ranges) ----
    # These are the hard safety clamps applied right before the write.
    JOINT_LIMITS_DEG: dict[str, tuple[float, float]] = {
        'neck_pitch': (-20.0,  65.0),   # URDF ≈ [-0.35, 1.13] rad
        'head_pitch': (-45.0,  17.0),   # URDF ≈ [-0.78, 0.30] rad
        'head_yaw':   (-29.0,  29.0),   # Conservative (Xbox ±0.5 rad)
        'head_roll':  (-29.0,  29.0),   # Conservative (Xbox ±0.5 rad)
    }

    def __init__(self) -> None:
        super().__init__('servo_interface_node')

        # ---- Declare parameters ----
        self.declare_parameter('serial_port', '/dev/ttyACM0')
        self.declare_parameter('baudrate', 1_000_000)
        self.declare_parameter('servo_acceleration', 50)
        self.declare_parameter('servo_goal_speed', 1000)
        self.declare_parameter('servo_kp', 32)
        self.declare_parameter('feedback_rate', 20.0)

        serial_port = self.get_parameter('serial_port').value
        baudrate = self.get_parameter('baudrate').value
        self.servo_accel = self.get_parameter('servo_acceleration').value
        self.servo_speed = self.get_parameter('servo_goal_speed').value
        self.servo_kp = self.get_parameter('servo_kp').value
        feedback_rate = self.get_parameter('feedback_rate').value

        # ---- Open the Feetech serial bus ----
        self.get_logger().info(
            f'Opening servo bus on {serial_port} @ {baudrate} baud …')
        try:
            self.io = FeetechSTS3215IO(serial_port, baudrate=baudrate)
        except Exception as exc:
            self.get_logger().error(f'Failed to open serial port: {exc}')
            raise RuntimeError(f'Servo bus init failed: {exc}') from exc
        self.get_logger().info('Servo bus opened')

        # ---- Configure each head servo ----
        self._configure_servos()

        # ---- Subscriber — joint commands from the head controller ----
        self.create_subscription(
            JointState, '/head/joint_commands',
            self._joint_command_cb, 10)

        # ---- Publisher — current servo positions (feedback) ----
        self.joint_state_pub = self.create_publisher(
            JointState, '/head/joint_states', 10)

        # ---- Feedback timer ----
        self.create_timer(1.0 / feedback_rate, self._publish_joint_states)

        # Track last commanded position (degrees) for fallback reads
        self._last_cmd_deg: dict[str, float] = {
            name: 0.0 for name in self.SERVO_MAP}

        self.get_logger().info('Servo interface node ready')

    # ==================================================================
    #  Servo initialisation
    # ==================================================================
    def _configure_servos(self) -> None:
        """Unlock EEPROM, set acceleration / speed / PID, then lock."""
        for name, sid in self.SERVO_MAP.items():
            try:
                self.io.set_lock({sid: 0})
                self.io.set_maximum_acceleration({sid: 0})
                self.io.set_acceleration({sid: self.servo_accel})
                self.io.set_goal_speed({sid: self.servo_speed})
                self.io.set_P_coefficient({sid: self.servo_kp})
                self.io.set_I_coefficient({sid: 0})
                self.io.set_D_coefficient({sid: 0})
                self.io.set_lock({sid: 1})
                self.get_logger().info(
                    f'  {name} (ID {sid}): configured  '
                    f'accel={self.servo_accel}  speed={self.servo_speed}  '
                    f'kp={self.servo_kp}')
            except Exception as exc:
                self.get_logger().error(
                    f'  {name} (ID {sid}): config FAILED — {exc}')

    # ==================================================================
    #  Command callback
    # ==================================================================
    def _joint_command_cb(self, msg: JointState) -> None:
        """Write target positions to the physical servos.

        Incoming positions are in **radians**; pypot expects **degrees**.
        """
        for name, position_rad in zip(msg.name, msg.position):
            if name not in self.SERVO_MAP:
                continue

            position_deg = math.degrees(position_rad)

            # Hard clamp to mechanical limits
            lo, hi = self.JOINT_LIMITS_DEG[name]
            position_deg = max(lo, min(hi, position_deg))

            sid = self.SERVO_MAP[name]
            try:
                self.io.set_goal_position({sid: position_deg})
                self._last_cmd_deg[name] = position_deg
            except Exception as exc:
                self.get_logger().warning(
                    f'Write failed {name} (ID {sid}): {exc}',
                    throttle_duration_sec=2.0)

    # ==================================================================
    #  Feedback publisher
    # ==================================================================
    def _publish_joint_states(self) -> None:
        """Read current positions from servos and publish as JointState."""
        msg = JointState()
        msg.header.stamp = self.get_clock().now().to_msg()

        for name, sid in self.SERVO_MAP.items():
            try:
                deg = self.io.get_present_position([sid])[0]
            except Exception:
                deg = self._last_cmd_deg[name]  # fallback

            msg.name.append(name)
            msg.position.append(math.radians(deg))

        self.joint_state_pub.publish(msg)

    # ==================================================================
    #  Cleanup
    # ==================================================================
    def destroy_node(self) -> None:
        self.get_logger().info('Shutting down servo interface …')
        # Optionally move head back to center before exit
        for name, sid in self.SERVO_MAP.items():
            try:
                self.io.set_goal_position({sid: 0.0})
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
