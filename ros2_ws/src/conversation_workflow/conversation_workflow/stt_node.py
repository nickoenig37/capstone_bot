import rclpy
from rclpy.node import Node
from std_srvs.srv import Trigger

from conversation_workflow.components.voice_activity_detector.voice_activity_detector import VoiceActivityDetector
from conversation_workflow.components.STT.STT import STT

class STTNode(Node):
    """
    A ROS2 Node that handles the "Listening Phase" of the conversation.
    It combines VAD (listening for silence) and STT (transcribing audio).
    """
    def __init__(self):
        super().__init__('stt_node')
        
        self.get_logger().info("--- Initializing STT Node ---")

        # Load VAD and STT models
        self.vad = VoiceActivityDetector()
        self.stt = STT()

        # Create a service for the manager node to call when it wants the robot to listen for speech
        # Uses the standard 'Trigger' service type:
        # Request: (empty)
        # Response: success (bool), message (string - the transcribed text)
        self.srv = self.create_service(Trigger, 'listen_for_speech', self.listen_callback)
                
        self.get_logger().info("STT Node Ready. Waiting for service request")

    def listen_callback(self, request, response):
        """
        Callback function for the 'listen_for_speech' service.
        This function uses VAD to listen for speech until silence is detected,
        then uses STT to transcribe the captured audio, and returns the transcription.
        """
        self.get_logger().info("Service 'listen_for_speech' called. Listening...")
        
        # Runs the VAD to capture audio until silence
        audio_data = self.vad.listen_until_silence()

        # If no audio was captured (e.g., timeout, interruption, or no speech), return a failure
        if audio_data is None:
            self.get_logger().warn("No speech detected or VAD interrupted.")
            response.success = False
            response.message = ""
            return response

        # Runs the STT to transcribe the captured audio
        self.get_logger().info(f"Speech detected ({len(audio_data)} samples). Transcribing...")
        transcription = self.stt.transcribe(audio_data)
        
        # Populates the response based on transcription result
        if transcription:
            self.get_logger().info(f"TRANSCRIPTION RESULT: '{transcription}'")
            response.success = True
            response.message = transcription
        else:
            self.get_logger().warn("Transcribed text was empty.")
            response.success = False
            response.message = ""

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