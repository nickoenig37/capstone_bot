import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import requests

class OllamaClientNode(Node):
    def __init__(self):
        super().__init__('ollama_client_node')
        self.publisher_ = self.create_publisher(String, 'ollama_response', 10)
        self.subscription = self.create_subscription(
            String,
            'ollama_request',
            self.listener_callback,
            10)
        self.subscription  # prevent unused variable warning
        self.get_logger().info("Ollama client node ready!")

    def listener_callback(self, msg):
        prompt = msg.data
        self.get_logger().info(f"Sending prompt: {prompt}")
        try:
            resp = requests.post(
                "http://127.0.0.1:5000/query",
                json={"prompt": prompt},
                timeout=60
            )
            data = resp.json()
            answer = data.get("response", data.get("error", ""))
            self.get_logger().info(f"Response: {answer}")
            out_msg = String()
            out_msg.data = answer
            self.publisher_.publish(out_msg)
        except Exception as e:
            self.get_logger().error(f"Failed to reach Ollama server: {e}")

def main(args=None):
    rclpy.init(args=args)
    node = OllamaClientNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()
