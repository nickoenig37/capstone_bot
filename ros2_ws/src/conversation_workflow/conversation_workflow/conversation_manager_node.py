import os
import random
import subprocess
import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, String
from std_srvs.srv import Trigger
from ament_index_python import get_package_share_directory

class State:
    IDLE = "IDLE"
    LISTENING = "LISTENING"
    THINKING = "THINKING"
    SPEAKING = "SPEAKING"

class ConversationManagerNode(Node):
    def __init__(self):
        super().__init__('conversation_manager_node')
        
        self.get_logger().info("--- Initializing Conversation Manager ---")
        self.state = State.IDLE

        # --- Load bootup sounds to play when the wake word is detected ---
        try:
            pkg_share = get_package_share_directory('conversation_workflow')
            bootup_dir = os.path.join(pkg_share, 'assets', 'bootup_sounds')
            self.bootup_files = [os.path.join(bootup_dir, f) for f in os.listdir(bootup_dir) if f.endswith('.wav')]
            
            if not self.bootup_files:
                self.get_logger().warn("Warning: No .wav files found in the 'bootup_sounds' directory.")
        except Exception as e:
            self.get_logger().error(f"Failed to load bootup sounds directory: {e}")
            self.bootup_files = []

        # --- Define the inputs, the subscriptions that the Manager listens to --- 
        self.create_subscription(Bool, '/waddle/wake_detected', self.on_wake_detected, 10) # Wake Word: When the user has spoken the wake word and the robot should start listening
        self.create_subscription(String, '/waddle/llm_output', self.on_llm_reply, 10)      # LLM Output: When the LLM has generated a response and the robot should speak it
        self.create_subscription(Bool, '/waddle/speech_done', self.on_tts_done, 10)        # TTS Done: When TTS has finished speaking and the robot can return to idle

        # --- Define the outputs, the publishers/services that the Manager uses ---
        self.stt_client = self.create_client(Trigger, 'listen_for_speech')                 # STT Service: To tell the robot to start listening
        self.llm_pub = self.create_publisher(String, '/waddle/llm_input', 10)              # LLM Input: To send text that the human said to the LLM node
        self.tts_pub = self.create_publisher(String, '/waddle/speak', 10)                  # TTS Input: To send generated text from the LLM to the TTS node

        self.get_logger().info("Manager Ready. State: IDLE")

    # --- Event Handlers ---
    def on_wake_detected(self, msg):
        """
        Triggers when the wake word is detected from the wake word node.
        Transitions the state from IDLE to LISTENING and calls the STT service to start listening.
        """
        # If we are already doing something, ignore the wake word. This prevents the robot from triggering itself while talking.
        if self.state != State.IDLE:
            return

        self.get_logger().info("WAKE DETECTED. Switching to LISTENING state.")
        self.state = State.LISTENING

        # Play a random bootup sound to indicate that the robot has heard the wake word and is listening
        self.get_logger().info("GOING TO PLAY")
        self.get_logger().info(f"Bootup files found: {len(self.bootup_files)}")
        if self.bootup_files:
            self.get_logger().info("FOUND FILES")
            sound_to_play = random.choice(self.bootup_files)

            # Use aplay (native Linux audio player). We use subprocess.run to block execution for the 0.5s the bootup sound plays.
            # If we don't block, the STT mic will open and record the bootup sound.
            subprocess.run(['aplay', '-q', sound_to_play])
        
        # Call STT Service asynchronously by first checking that the stt client is available, and then calling it
        if not self.stt_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().error("STT Service not available!")
            self.state = State.IDLE # Reset if fail
            return

        req = Trigger.Request()
        future = self.stt_client.call_async(req)
        future.add_done_callback(self.on_stt_complete)

    def on_stt_complete(self, future):
        """
        Triggers when the STT service has converted the user's speech to text.
        Transitions from LISTENING to THINKING and sends the text to the LLM node to start generating a response.
        """
        try:
            # Get the response from the future
            response = future.result()
            user_text = response.message

            # If the STT transcription was successful, transition to THINKING and send the prompt to the LLM
            if response.success and user_text:
                self.get_logger().info(f"Heard: '{user_text}'. Switching to THINKING.")
                self.state = State.THINKING

                # Send the user's text to the LLM
                msg = String()
                msg.data = user_text
                self.llm_pub.publish(msg)
            else:
                self.get_logger().warn("Heard nothing or error. Returning to IDLE.")
                self.state = State.IDLE

        except Exception as e:
            self.get_logger().error(f"Service call failed: {e}")
            self.state = State.IDLE

    def on_llm_reply(self, msg):
        """
        Triggers when the LLM has generated a response and the robot should speak it.
        Transitions from THINKING to SPEAKING, and sends the generated text to the TTS node.
        """
        # Only accept LLM output if we are actually waiting for it
        if self.state != State.THINKING:
            return

        ai_response = msg.data
        self.get_logger().info(f"LLM response: '{ai_response}'. Switching to SPEAKING.")
        
        self.state = State.SPEAKING
        self.tts_pub.publish(msg)

    def on_tts_done(self, msg):
        """
        Triggers when the TTS node has finished speaking.
        Transitions from SPEAKING to IDLE, and resets the state to be ready for the next interaction.
        """
        if self.state == State.SPEAKING:
            self.get_logger().info("Interaction Complete. Returning to IDLE.")
            self.state = State.IDLE

def main(args=None):
    rclpy.init(args=args)
    node = ConversationManagerNode()

    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()