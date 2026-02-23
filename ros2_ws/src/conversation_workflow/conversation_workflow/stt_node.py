#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import numpy as np

from conversation_workflow.srv import Transcribe 
from conversation_workflow.components.STT.STT import STT

class STTNode(Node):
    """
    A ROS2 Node that handles the STT of the conversation.
    """
    def __init__(self):
        super().__init__('stt_node')

        # Load VAD and STT models
        self.get_logger().info("--- Initializing STT Node ---")
        self.stt = STT()

        # Service server to receive audio data
        self.srv = self.create_service(Transcribe, 'transcribe_audio', self.transcribe_callback)
        
        # Publisher to send the resulting text to the Conversation Manager
        self.text_pub = self.create_publisher(String, '/waddle/user_text', 10)
                
        self.get_logger().info("STT Node Ready. Waiting for service request with audio payload.")

    def transcribe_callback(self, request, response):
        """
        Callback function for the 'transcribe_audio' service. It receives audio data in the form of an array of int16 samples,
        processes it through the STT model,and publishes the transcribed text to the Conversation Manager.
        """
        self.get_logger().info(f"Received audio payload ({len(request.audio_data)} samples). Transcribing...")
        
        # Reconstruct numpy array from ROS 2 list, and convert to float32 for the STT model
        audio_int16 = np.array(request.audio_data, dtype=np.int16)
        audio_float32 = audio_int16.astype(np.float32) / 32768.0

        # Trancribe the audio using the STT model
        transcription = self.stt.transcribe(audio_float32)
        
        # Log the transcription result and publish it to the Conversation Manager if it's not empty
        if transcription:
            self.get_logger().info(f"TRANSCRIPTION: '{transcription}'")
            
            msg = String()
            msg.data = transcription
            self.text_pub.publish(msg)
            
            response.success = True
        else:
            self.get_logger().warn("Transcribed text was empty.")
            response.success = False

        return response

def main(args=None):
    rclpy.init(args=args)
    node = STTNode()
    
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"Error: {e}")
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()