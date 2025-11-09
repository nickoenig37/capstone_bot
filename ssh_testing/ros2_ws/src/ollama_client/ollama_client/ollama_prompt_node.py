import rclpy
from rclpy.node import Node
from std_msgs.msg import String

class OllamaPromptNode(Node):
    def __init__(self):
        super().__init__('ollama_prompt_node')
        self.publisher_ = self.create_publisher(String, 'ollama_request', 10)
        self.get_logger().info("Ollama prompt node ready! Type your prompt and press Enter.\n(Type 'exit' to quit.)")

        # Simple loop that keeps asking for input
        try:
            while rclpy.ok():
                prompt = input("🧠 Prompt> ").strip()
                if prompt.lower() in ('exit', 'quit'):
                    self.get_logger().info("Exiting Ollama prompt node.")
                    break
                if not prompt:
                    continue
                msg = String()
                msg.data = prompt
                self.publisher_.publish(msg)
                self.get_logger().info(f"Sent prompt: {prompt}")
        except KeyboardInterrupt:
            self.get_logger().info("Keyboard interrupt, shutting down.")

def main(args=None):
    rclpy.init(args=args)
    OllamaPromptNode()
    rclpy.shutdown()

if __name__ == '__main__':
    main()
