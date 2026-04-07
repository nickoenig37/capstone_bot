import rclpy
from rclpy.node import Node
from std_msgs.msg import String
from std_msgs.msg import Empty
from std_msgs.msg import Float32
from std_msgs.msg import Bool
from waddle.walk import RLWalk

class WalkNode(Node):
    """
    Walk node to run the Robot walking model in ROS2. This allows the walking to communicate with
    other ROS packages/nodes, such as the camera node and the conversation workflow node.
    """
    def __init__(self):
        super().__init__("walk_node")

        # Retrieve all parameters, with the onnx_model_path being required and the others having defaults
        self.declare_parameter("onnx_model_path", "")
        onnx_model_path = self.get_parameter("onnx_model_path").value
        if not onnx_model_path:
            raise ValueError("Parameter 'onnx_model_path' is required.")

        self.declare_parameter("polynomial_coefficients_path", "./src/waddle/waddle/config/model/polynomial_coefficients.pkl")
        self.declare_parameter("emotes_path", "./src/waddle/waddle/config/emotes")
        self.declare_parameter("sounds_path", "./src/waddle/waddle/config/sounds")

        # Initiate the walking model
        self.walk = RLWalk(
            onnx_model_path=onnx_model_path,
            duck_config_path="./src/waddle/waddle/config/duck_config/duck_config.json",
            polynomial_coefficients_path=self.get_parameter("polynomial_coefficients_path").value,
            emotes_path=self.get_parameter("emotes_path").value,
            sounds_path=self.get_parameter("sounds_path").value
        )

        # Set up a timer to call the walk step function at a fixed frequency
        control_freq = 50.0
        self.timer = self.create_timer(1.0 / control_freq, self.walk_step)

        # Accept emote, sound, and picture requests from other nodes via a topic
        self.emote_request_sub = self.create_subscription(String, "/walk/request_emote", self._on_emote_request, 10)
        self.picture_request_sub = self.create_subscription(Empty, "/walk/request_picture", self._on_picture_request, 10)
        self.party_time_request_sub = self.create_subscription(Empty, "/walk/request_party_time", self._on_party_time_request, 10)
        self.sleep_request_sub = self.create_subscription(Empty, "/walk/request_sleep", self._on_sleep_request, 10)
        self.sound_volume_pub = self.create_publisher(Float32, "/walk/sound_volume", 10)
        self.enable_conversation_pub = self.create_publisher(Bool, "/walk/EnableConversation", 10)

        self.get_logger().info("walk_node started")

    def _on_emote_request(self, msg: String):
        emote_name = msg.data.strip()
        accepted, reason = self.walk.request_emote(emote_name)

        if accepted:
            self.get_logger().info(f"Emote request accepted: {emote_name}")
        else:
            self.get_logger().warn(f"Emote request rejected: {reason}")

    def _on_picture_request(self, _: Empty):
        accepted, reason = self.walk.request_picture()

        if accepted:
            self.get_logger().info("Picture request accepted")
        else:
            self.get_logger().warn(f"Picture request rejected: {reason}")

    def _on_party_time_request(self, _: Empty):
        accepted, reason = self.walk.request_party_time()

        if accepted:
            self.get_logger().info("Party time request accepted")
        else:
            self.get_logger().warn(f"Party time request rejected: {reason}")

    def _on_sleep_request(self, msg: Empty):
        accepted, reason = self.walk.request_sleep()

        if accepted:
            self.get_logger().info("Sleep request accepted")
        else:
            self.get_logger().warn(f"Sleep request rejected: {reason}")

    def walk_step(self):
        """
        Takes one control step of the walking model.
        """
        try:
            # Take a step of the walk, and check if we should keep running or shut down the node
            keep_running = self.walk.step()

            sound_volume_msg = Float32()
            sound_volume_msg.data = float(self.walk.sound_volume)
            self.sound_volume_pub.publish(sound_volume_msg)

            enable_conversation_msg = Bool()
            enable_conversation_msg.data = bool(self.walk.stand_hold_active)
            self.enable_conversation_pub.publish(enable_conversation_msg)

            if not keep_running:
                self.get_logger().warn("Walk requested stop; shutting down ROS")
                rclpy.shutdown()
        except Exception as exc:
            self.get_logger().error(f"walk step failed: {exc}")
            rclpy.shutdown()

    def destroy_node(self):
        try:
            self.walk.shutdown()
        except Exception:
            pass
        return super().destroy_node()

def main():
    rclpy.init()
    node = WalkNode()
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == "__main__":
    main()
