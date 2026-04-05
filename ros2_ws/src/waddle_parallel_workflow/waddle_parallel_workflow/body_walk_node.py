from __future__ import annotations

import rclpy
from rclpy.node import Node
from std_msgs.msg import Empty
from std_msgs.msg import Bool, String

from waddle_parallel_workflow.bridge_hwi import ROSBridgeHWI, bind_node

import waddle.walk as waddle_walk


def _as_bool(value) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ('1', 'true', 'yes', 'on')
    return bool(value)


class BodyWalkNode(Node):
    """ROS wrapper around the existing walking policy without direct bus access."""

    def __init__(self) -> None:
        super().__init__('body_walk_node')

        self.declare_parameter(
            'onnx_model_path',
            '/home/waddle/capstone_bot/ros2_ws/src/waddle/waddle/config/model/WADDLE_BEST_ONNX_333.onnx',
        )
        self.declare_parameter(
            'duck_config_path',
            '/home/waddle/capstone_bot/ros2_ws/src/waddle/waddle/config/duck_config/duck_config.json',
        )
        self.declare_parameter(
            'polynomial_coefficients_path',
            '/home/waddle/capstone_bot/ros2_ws/src/waddle/waddle/config/model/polynomial_coefficients.pkl',
        )
        self.declare_parameter(
            'emotes_path',
            '/home/waddle/capstone_bot/ros2_ws/src/waddle/waddle/config/emotes',
        )
        self.declare_parameter(
            'sounds_path',
            '/home/waddle/capstone_bot/ros2_ws/src/waddle/waddle/config/sounds',
        )
        self.declare_parameter('control_freq', 50.0)
        self.declare_parameter('commands', False)
        self.declare_parameter('pitch_bias', 0.0)
        self.declare_parameter('action_scale', 0.25)
        self.declare_parameter('save_obs', False)
        self.declare_parameter('replay_obs', '')
        self.declare_parameter('cutoff_frequency', '')

        bind_node(self)
        waddle_walk.HWI = ROSBridgeHWI

        control_freq = float(self.get_parameter('control_freq').value)
        commands = _as_bool(self.get_parameter('commands').value)
        replay_obs = str(self.get_parameter('replay_obs').value) or None
        cutoff_frequency_value = str(self.get_parameter('cutoff_frequency').value)
        cutoff_frequency = float(cutoff_frequency_value) if cutoff_frequency_value else None

        try:
            self.walk = waddle_walk.RLWalk(
                onnx_model_path=self.get_parameter('onnx_model_path').value,
                duck_config_path=self.get_parameter('duck_config_path').value,
                polynomial_coefficients_path=self.get_parameter('polynomial_coefficients_path').value,
                emotes_path=self.get_parameter('emotes_path').value,
                sounds_path=self.get_parameter('sounds_path').value,
                commands=commands,
                control_freq=control_freq,
                pitch_bias=float(self.get_parameter('pitch_bias').value),
                action_scale=float(self.get_parameter('action_scale').value),
                save_obs=_as_bool(self.get_parameter('save_obs').value),
                replay_obs=replay_obs,
                cutoff_frequency=cutoff_frequency,
            )
        except Exception as exc:
            if commands:
                self.get_logger().warning(
                    f'Xbox walking input unavailable ({exc}); continuing without controller.')
                self.walk = waddle_walk.RLWalk(
                    onnx_model_path=self.get_parameter('onnx_model_path').value,
                    duck_config_path=self.get_parameter('duck_config_path').value,
                    polynomial_coefficients_path=self.get_parameter('polynomial_coefficients_path').value,
                    emotes_path=self.get_parameter('emotes_path').value,
                    sounds_path=self.get_parameter('sounds_path').value,
                    commands=False,
                    control_freq=control_freq,
                    pitch_bias=float(self.get_parameter('pitch_bias').value),
                    action_scale=float(self.get_parameter('action_scale').value),
                    save_obs=_as_bool(self.get_parameter('save_obs').value),
                    replay_obs=replay_obs,
                    cutoff_frequency=cutoff_frequency,
                )
                commands = False
            else:
                raise

        self.walk_mode_pub = self.create_publisher(String, '/walk/head_mode', 10)
        self.walk_emote_active_pub = self.create_publisher(Bool, '/walk/emote_active', 10)
        self.walk_emote_finished_pub = self.create_publisher(String, '/walk/emote_finished', 10)

        self.emote_request_sub = self.create_subscription(
            String, '/walk/request_emote', self._on_emote_request, 10)
        self.picture_request_sub = self.create_subscription(
            Empty, '/walk/request_picture', self._on_picture_request, 10)
        self.party_time_request_sub = self.create_subscription(
            Empty, '/walk/request_party_time', self._on_party_time_request, 10)
        self.sleep_request_sub = self.create_subscription(
            Empty, '/walk/request_sleep', self._on_sleep_request, 10)

        self._last_head_mode = None
        self._last_emote_active = None
        self._requested_emote_name = None
        self._active_emote_name = None
        self._was_emote_playing = False
        self._head_mode = 'walk'

        self.timer = self.create_timer(1.0 / control_freq, self.walk_step)

        self.get_logger().info('Body walk node started - commands go through the ROS bridge')

    def walk_step(self) -> None:
        try:
            keep_running = self.walk.step()
            self._publish_walk_state()
            if not keep_running:
                self.get_logger().warn('Walk requested stop; shutting down ROS')
                rclpy.shutdown()
        except Exception as exc:
            self.get_logger().error(f'walk step failed: {exc}')
            rclpy.shutdown()

    def _publish_walk_state(self) -> None:
        buttons = getattr(self.walk, 'buttons', None)
        if buttons is not None and getattr(buttons, 'RB', None) is not None and buttons.RB.triggered:
            self._head_mode = 'track' if self._head_mode == 'walk' else 'walk'

        head_mode = self._head_mode

        if self._last_head_mode != head_mode:
            mode_msg = String()
            mode_msg.data = head_mode
            self.walk_mode_pub.publish(mode_msg)
            self._last_head_mode = head_mode

        emote_active = bool(self.walk.emote_manager.playing)
        if self._last_emote_active != emote_active:
            emote_msg = Bool()
            emote_msg.data = emote_active
            self.walk_emote_active_pub.publish(emote_msg)
            self._last_emote_active = emote_active

        if emote_active and not self._was_emote_playing:
            self._active_emote_name = self._requested_emote_name
            self._requested_emote_name = None

        if not emote_active and self._was_emote_playing and self._active_emote_name:
            done_msg = String()
            done_msg.data = self._active_emote_name
            self.walk_emote_finished_pub.publish(done_msg)
            self.get_logger().info(f'Emote finished: {self._active_emote_name}')
            self._active_emote_name = None

        self._was_emote_playing = emote_active

    def _on_emote_request(self, msg: String) -> None:
        emote_name = msg.data.strip()
        accepted, reason = self.walk.request_emote(emote_name)

        if accepted:
            self._requested_emote_name = emote_name
            self.get_logger().info(f'Emote request accepted: {emote_name}')
        else:
            self.get_logger().warn(f'Emote request rejected: {reason}')

    def _on_picture_request(self, _: Empty) -> None:
        accepted, reason = self.walk.request_picture()

        if accepted:
            self.get_logger().info('Picture request accepted')
        else:
            self.get_logger().warn(f'Picture request rejected: {reason}')

    def _on_party_time_request(self, _: Empty) -> None:
        accepted, reason = self.walk.request_party_time()

        if accepted:
            self.get_logger().info('Party time request accepted')
        else:
            self.get_logger().warn(f'Party time request rejected: {reason}')

    def _on_sleep_request(self, _: Empty) -> None:
        accepted, reason = self.walk.request_sleep()

        if accepted:
            self.get_logger().info('Sleep request accepted')
        else:
            self.get_logger().warn(f'Sleep request rejected: {reason}')

    def destroy_node(self):
        try:
            self.walk.shutdown()
        except Exception:
            pass
        return super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = BodyWalkNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()