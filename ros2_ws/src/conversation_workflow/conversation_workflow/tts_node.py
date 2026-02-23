#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from std_msgs.msg import String, Bool

from conversation_workflow.components.TTS.TTS import TTS

class TTSNode(Node):
    """
    A ROS2 Node that converts text to speech.
    
    Communication Pattern:
    1. Subscribes to '/waddle/speak' (String) -> When message received, it speaks.
    2. Publishes to '/waddle/speech_done' (Bool) -> Publishes True when audio finishes.
    """
    def __init__(self):
        super().__init__('tts_node')
        
        self.get_logger().info("--- Initializing TTS Node ---")
        
        # Load TTS engine
        self.tts = TTS()
        
        # Subscribe to the topic '/waddle/speak' of type String, executing speak_callback when a message is received
        self.subscription = self.create_subscription(
            String,
            '/waddle/speak',
            self.speak_callback,
            10
        )
        
        # Create a publisher to the topic '/waddle/speech_done' of type Bool, indicating when speech is finished for the manager node
        self.done_publisher = self.create_publisher(Bool, '/waddle/speech_done', 10)
        
        self.get_logger().info("TTS Node Ready. Listening on topic '/waddle/speak'")

    def speak_callback(self, msg):
        text = msg.data
        if not text:
            return

        # This blocks until speech is done to ensure no overlap with listening
        self.get_logger().info(f"Received request to speak: '{text}'")
        self.tts.speak(text)
        self.get_logger().info("Audio finished. Signaling completion...")
        
        # Notify the system that speech is done
        done_msg = Bool()
        done_msg.data = True
        self.done_publisher.publish(done_msg)

def main(args=None):
    rclpy.init(args=args)
    node = TTSNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()