#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from std_msgs.msg import String, Bool, Float32
import threading
import queue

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
        self.sound_volume = 0.5

        # Create a thread-safe queue to hold incoming sentences from the LLM stream as responses come in sentences
        self.speech_queue = queue.Queue()

        # Start a background worker thread to process the audio
        self.worker_thread = threading.Thread(target=self.process_queue, daemon=True)
        self.worker_thread.start()
        
        # Subscribe to the topic '/waddle/speak' of type String, executing speak_callback when a message is received
        self.subscription = self.create_subscription(String, '/waddle/speak', self.speak_callback, 10)
        self.sound_volume_sub = self.create_subscription(Float32, '/walk/sound_volume', self.sound_volume_callback, 10)
        self.interrupt_sub = self.create_subscription(Bool, '/waddle/interrupt_speech', self.interrupt_callback, 10)
        
        # Create a publisher to the topic '/waddle/speech_done' of type Bool, indicating when speech is finished for the manager node
        self.done_publisher = self.create_publisher(Bool, '/waddle/speech_done', 10)
        
        self.get_logger().info("TTS Node Ready. Listening on topic '/waddle/speak'")

    def sound_volume_callback(self, msg: Float32):
        self.sound_volume = max(0.0, min(5.0, float(msg.data)))
        self.tts.set_volume(self.sound_volume)

    def speak_callback(self, msg):
        """
        Instantly drops incoming text into the queue and returns control to ROS2.
        """
        text = msg.data
        if not text:
            return

        # Put the incoming text into the queue for the background thread
        self.speech_queue.put(text)

    def interrupt_callback(self, msg: Bool):
        if not msg.data:
            return

        self.get_logger().info("Interrupt received. Stopping current speech and clearing queue.")
        self.tts.stop()

        while True:
            try:
                _ = self.speech_queue.get_nowait()
                self.speech_queue.task_done()
            except queue.Empty:
                break

    def process_queue(self):
        """
        Background loop that generates and plays audio sequentially.
        """
        while True:
            # This will block until a new sentence is available in the queue
            text = self.speech_queue.get()
            
            if text == "<EOF>":
                self.get_logger().info("EOF reached. Audio stream finished. Signaling completion...")
                done_msg = Bool()
                done_msg.data = True
                self.done_publisher.publish(done_msg)
            else:
                self.get_logger().info(f"Speaking chunk: '{text}'")
                self.tts.speak(text) # Blocks the background thread, but NOT the ROS2 node
            
            # Mark task as done
            self.speech_queue.task_done()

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