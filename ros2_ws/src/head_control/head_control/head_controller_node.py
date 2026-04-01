#!/usr/bin/env python3
"""
Head Controller Node — PID visual servoing for eye contact.

Takes the normalised ``head_offset`` from the person‑tracking node and
drives head‑servo angles so that the tracked person stays centred in the
camera frame.

Modes (published on ``~/mode``)
-------------------------------
* **tracking** — PID drives head toward the detected person.
* **manual**   — Xbox controller (or any external source) overrides
  tracking.  Automatically expires after ``manual_override_timeout``
  seconds of inactivity.
* **idle**     — No target and no manual input; head slowly returns to
  the neutral (0, 0) position.

Subscribed Topics
-----------------
/person_tracking_node/head_offset    (geometry_msgs/Point)
    Normalised offset from camera centre — see person_tracking README.
/person_tracking_node/tracking_active (std_msgs/Bool)
    Whether a person is actively being tracked.
/head/manual_command                  (geometry_msgs/Point)
    Manual head override (e.g. from an Xbox controller).
    ``x`` ∈ [-1, 1] → yaw,  ``y`` ∈ [-1, 1] → pitch.
/head/joint_states                    (sensor_msgs/JointState)
    Optional feedback from the servo interface.

Published Topics
----------------
/head/joint_commands  (sensor_msgs/JointState)
    Target joint positions in **radians**.
~/mode               (std_msgs/String)
    Current controller mode: ``tracking``, ``manual``, or ``idle``.
"""

import math
import time

import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Point
from sensor_msgs.msg import JointState
from std_msgs.msg import Bool, String


# ======================================================================
#  Simple PID controller
# ======================================================================
class PID:
    """Velocity‑output PID with anti‑windup clamping."""

    def __init__(self, kp: float, ki: float, kd: float,
                 out_min: float, out_max: float) -> None:
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.out_min = out_min
        self.out_max = out_max

        self._integral = 0.0
        self._prev_error = 0.0
        self._initialised = False

    def reset(self) -> None:
        self._integral = 0.0
        self._prev_error = 0.0
        self._initialised = False

    def compute(self, error: float, dt: float) -> float:
        if dt <= 0.0:
            return 0.0

        # First call — P‑only (no derivative spike)
        if not self._initialised:
            self._prev_error = error
            self._initialised = True
            return max(self.out_min, min(self.out_max, self.kp * error))

        # P
        p = self.kp * error

        # I (with anti‑windup)
        self._integral += error * dt
        max_i = (self.out_max - self.out_min) / max(self.ki, 1e-9)
        self._integral = max(-max_i, min(max_i, self._integral))
        i = self.ki * self._integral

        # D
        d = self.kd * (error - self._prev_error) / dt
        self._prev_error = error

        return max(self.out_min, min(self.out_max, p + i + d))


# ======================================================================
#  Head Controller Node
# ======================================================================
class HeadControllerNode(Node):
    """PID‑based head controller for visual person tracking."""

    def __init__(self) -> None:
        super().__init__('head_controller_node')

        # ---- Parameters: PID gains ----
        self.declare_parameter('yaw_kp', 1.0)
        self.declare_parameter('yaw_ki', 0.0)
        self.declare_parameter('yaw_kd', 0.05)
        self.declare_parameter('yaw_max_velocity', 1.5)     # rad/s

        self.declare_parameter('pitch_kp', 0.8)
        self.declare_parameter('pitch_ki', 0.0)
        self.declare_parameter('pitch_kd', 0.05)
        self.declare_parameter('pitch_max_velocity', 1.0)   # rad/s

        # ---- Parameters: behaviour ----
        self.declare_parameter('control_rate', 30.0)            # Hz
        self.declare_parameter('deadzone', 0.05)                # ignore |error| < this
        self.declare_parameter('return_to_center_speed', 0.25)  # rad/s when idle
        self.declare_parameter('manual_override_timeout', 0.5)  # seconds
        self.declare_parameter('hold_timeout', 2.0)             # seconds to hold position after losing target

        # ---- Parameters: joint limits (radians) ----
        #   Conservative defaults taken from the Xbox controller ranges.
        self.declare_parameter('yaw_min', -1.257)
        self.declare_parameter('yaw_max',  1.257)
        self.declare_parameter('pitch_min', -0.784)
        self.declare_parameter('pitch_max',  0.436)

        # ---- Parameters: sign inversion ----
        #   Flip these if the head moves the WRONG direction on first test.
        self.declare_parameter('invert_yaw', True)
        self.declare_parameter('invert_pitch', False)

        # ---- Read all parameters ----
        yaw_kp = self.get_parameter('yaw_kp').value
        yaw_ki = self.get_parameter('yaw_ki').value
        yaw_kd = self.get_parameter('yaw_kd').value
        yaw_max_vel = self.get_parameter('yaw_max_velocity').value

        pitch_kp = self.get_parameter('pitch_kp').value
        pitch_ki = self.get_parameter('pitch_ki').value
        pitch_kd = self.get_parameter('pitch_kd').value
        pitch_max_vel = self.get_parameter('pitch_max_velocity').value

        self.control_rate = self.get_parameter('control_rate').value
        self.deadzone = self.get_parameter('deadzone').value
        self.return_speed = self.get_parameter('return_to_center_speed').value
        self.manual_timeout = self.get_parameter('manual_override_timeout').value
        self.hold_timeout = self.get_parameter('hold_timeout').value

        self.yaw_limits = (
            self.get_parameter('yaw_min').value,
            self.get_parameter('yaw_max').value,
        )
        self.pitch_limits = (
            self.get_parameter('pitch_min').value,
            self.get_parameter('pitch_max').value,
        )

        self.invert_yaw = self.get_parameter('invert_yaw').value
        self.invert_pitch = self.get_parameter('invert_pitch').value

        # ---- PID controllers (output = angular velocity in rad/s) ----
        self.yaw_pid = PID(yaw_kp, yaw_ki, yaw_kd,
                           -yaw_max_vel, yaw_max_vel)
        self.pitch_pid = PID(pitch_kp, pitch_ki, pitch_kd,
                             -pitch_max_vel, pitch_max_vel)

        # ---- Internal state ----
        self.current_yaw: float = 0.0     # rad, commanded yaw
        self.current_pitch: float = 0.0   # rad, commanded pitch
        self.tracking_active: bool = False
        self.manual_override: bool = False
        self.last_manual_time: float = 0.0
        self.last_offset = Point()         # most recent head_offset
        self.last_tracking_time: float = 0.0  # monotonic time of last active tracking

        # ---- Subscribers ----
        self.create_subscription(
            Point,
            '/person_tracking_node/head_offset',
            self._head_offset_cb, 10)

        self.create_subscription(
            Bool,
            '/person_tracking_node/tracking_active',
            self._tracking_active_cb, 10)

        self.create_subscription(
            Point,
            '/head/manual_command',
            self._manual_command_cb, 10)

        self.create_subscription(
            JointState,
            '/head/joint_states',
            self._joint_states_cb, 10)

        # ---- Publishers ----
        self.joint_cmd_pub = self.create_publisher(
            JointState, '/head/joint_commands', 10)

        self.mode_pub = self.create_publisher(
            String, '~/mode', 10)

        # ---- Control loop ----
        self.create_timer(1.0 / self.control_rate, self._control_loop)

        self.get_logger().info(
            f'Head controller started  '
            f'yaw_kp={yaw_kp}  pitch_kp={pitch_kp}  '
            f'rate={self.control_rate} Hz  '
            f'invert_yaw={self.invert_yaw}  invert_pitch={self.invert_pitch}')

    # ==================================================================
    #  Subscriber callbacks
    # ==================================================================
    def _head_offset_cb(self, msg: Point) -> None:
        self.last_offset = msg

    def _tracking_active_cb(self, msg: Bool) -> None:
        if self.tracking_active and not msg.data:
            # Tracking just stopped — reset PIDs so there is no integral
            # wind‑up or derivative spike when it resumes.
            self.yaw_pid.reset()
            self.pitch_pid.reset()
        self.tracking_active = msg.data

    def _manual_command_cb(self, msg: Point) -> None:
        """Xbox (or other) manual head override.

        ``msg.x`` ∈ [-1, 1] → maps linearly to yaw limits.
        ``msg.y`` ∈ [-1, 1] → maps linearly to pitch limits.
        """
        self.manual_override = True
        self.last_manual_time = time.monotonic()

        # Direct mapping: joystick deflection → absolute angle
        if msg.x >= 0:
            self.current_yaw = msg.x * self.yaw_limits[1]
        else:
            self.current_yaw = -msg.x * self.yaw_limits[0]

        if msg.y >= 0:
            self.current_pitch = msg.y * self.pitch_limits[1]
        else:
            self.current_pitch = -msg.y * self.pitch_limits[0]

    def _joint_states_cb(self, msg: JointState) -> None:
        """Placeholder for future closed‑loop feedback."""
        pass

    # ==================================================================
    #  Control loop (runs at ``control_rate`` Hz)
    # ==================================================================
    def _control_loop(self) -> None:
        dt = 1.0 / self.control_rate

        # --- Manual override expiry ---
        if self.manual_override:
            if time.monotonic() - self.last_manual_time > self.manual_timeout:
                self.manual_override = False
                self.get_logger().info(
                    'Manual override expired → resuming auto',
                    throttle_duration_sec=2.0)

        # --- Determine mode & compute target ---
        if self.manual_override:
            mode = 'manual'
            # Position already set by _manual_command_cb
        elif self.tracking_active:
            mode = 'tracking'
            self.last_tracking_time = time.monotonic()
            self._run_tracking_pid(dt)
        elif time.monotonic() - self.last_tracking_time < self.hold_timeout:
            mode = 'hold'
            # Hold current position — do not move
        else:
            mode = 'idle'
            self._return_to_center(dt)

        # --- Clamp to joint limits ---
        self.current_yaw = max(self.yaw_limits[0],
                               min(self.yaw_limits[1], self.current_yaw))
        self.current_pitch = max(self.pitch_limits[0],
                                 min(self.pitch_limits[1], self.current_pitch))

        # --- Publish joint command ---
        cmd = JointState()
        cmd.header.stamp = self.get_clock().now().to_msg()
        cmd.name = ['head_yaw', 'neck_pitch']
        cmd.position = [self.current_yaw, self.current_pitch]
        self.joint_cmd_pub.publish(cmd)

        # --- Publish mode ---
        mode_msg = String()
        mode_msg.data = mode
        self.mode_pub.publish(mode_msg)

    # ==================================================================
    #  Tracking PID
    # ==================================================================
    def _run_tracking_pid(self, dt: float) -> None:
        """Convert normalised head offset into joint‑angle increments.

        The person_tracking node publishes:
          * ``head_offset.x > 0`` → person is to the **right** of centre
          * ``head_offset.y > 0`` → person is **below** centre

        The PID outputs an angular velocity (rad/s) which is integrated
        (multiplied by *dt*) to produce a position delta.

        **Sign conventions** depend on the physical servo directions.
        The ``invert_yaw`` / ``invert_pitch`` parameters let you flip
        the sign without changing code.
        """
        error_x = self.last_offset.x
        error_y = self.last_offset.y

        # Dead‑zone — ignore tiny offsets to prevent jitter
        if abs(error_x) < self.deadzone:
            error_x = 0.0
        if abs(error_y) < self.deadzone:
            error_y = 0.0

        # PID → velocity (rad/s)
        yaw_vel = self.yaw_pid.compute(error_x, dt)
        pitch_vel = self.pitch_pid.compute(error_y, dt)

        # Apply sign inversion if needed
        if self.invert_yaw:
            yaw_vel = -yaw_vel
        if self.invert_pitch:
            pitch_vel = -pitch_vel

        # Integrate velocity → position
        self.current_yaw += yaw_vel * dt
        self.current_pitch += pitch_vel * dt

    # ==================================================================
    #  Idle — return to centre
    # ==================================================================
    def _return_to_center(self, dt: float) -> None:
        """Slowly return both axes to 0 (neutral) when idle."""
        step = self.return_speed * dt

        if abs(self.current_yaw) > step:
            self.current_yaw -= step * (
                1.0 if self.current_yaw > 0.0 else -1.0)
        else:
            self.current_yaw = 0.0

        if abs(self.current_pitch) > step:
            self.current_pitch -= step * (
                1.0 if self.current_pitch > 0.0 else -1.0)
        else:
            self.current_pitch = 0.0


# ======================================================================
#  Entry point
# ======================================================================
def main(args=None):
    rclpy.init(args=args)
    node = HeadControllerNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
