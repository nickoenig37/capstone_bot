#!/usr/bin/env python3

import os
import random
import subprocess
from enum import Enum, auto
import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool, String
from ament_index_python import get_package_share_directory

class ManagerState(Enum):
    IDLE = auto()
    LISTENING = auto()
    THINKING = auto()
    SPEAKING = auto()
    WAITING_FOR_FOLLOW_UP = auto()

class ConversationManagerNode(Node):
    def __init__(self):
        super().__init__('conversation_manager_node')
        
        self.get_logger().info("--- Initializing Conversation Manager ---")
        self.state = ManagerState.IDLE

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
        self.create_subscription(Bool, '/waddle/wake_detected', self.on_wake_detected, 10)          # Wake Word: When the user has spoken the wake word and the robot should start listening
        self.create_subscription(String, '/waddle/user_text', self.on_user_text, 10)                # User Text: When the user has finished speaking and the transcribed text is ready to be sent to the LLM
        self.create_subscription(String, '/waddle/llm_output', self.on_llm_reply, 10)               # LLM Output: When the LLM has generated a response and the robot should speak it
        self.create_subscription(Bool, '/waddle/speech_done', self.on_tts_done, 10)                 # TTS Done: When TTS has finished speaking and the robot can return to idle
        self.create_subscription(Bool, '/waddle/follow_up_timeout', self.on_follow_up_timeout, 10)  # Follow-up Timeout: When the user does not speak within the follow-up timeout window and the robot should reset to idle

        # --- Define the outputs, the publishers/services that the Manager uses ---
        self.llm_pub = self.create_publisher(String, '/waddle/llm_input', 10)                       # LLM Input: To send text that the human said to the LLM node
        self.tts_pub = self.create_publisher(String, '/waddle/speak', 10)                           # TTS Input: To send generated text from the LLM to the TTS node

        self.get_logger().info("Manager Ready. State: IDLE")

    # --- Event Handlers ---
    def on_wake_detected(self, msg):
        """
        Triggers when the wake word is detected from the wake word node.
        Transitions the state from IDLE to LISTENING and plays a random bootup sound.
        """
        # If we are already doing something, ignore the wake word. This prevents the robot from triggering itself while talking.
        if self.state != ManagerState.IDLE:
            return

        self.get_logger().info("WAKE DETECTED. Playing sound and switching to LISTENING state.")
        self.state = ManagerState.LISTENING

        # Play a random bootup sound to indicate the robot is now listening for user input
        if self.bootup_files:
            sound_to_play = random.choice(self.bootup_files)
            subprocess.run(['aplay', '-q', sound_to_play])

    def on_user_text(self, msg):
        """
        Triggers when the user has finished speaking and the transcribed text is ready from the STT node.
        """
        if self.state not in [ManagerState.LISTENING, ManagerState.WAITING_FOR_FOLLOW_UP]:
            return

        user_text = msg.data
        self.get_logger().info(f"Heard: '{user_text}'. Sending to LLM...")
        self.state = ManagerState.THINKING
        self.llm_pub.publish(msg)

    def on_llm_reply(self, msg):
        """
        Triggers when the LLM has generated a response and the robot should speak it.
        Transitions from THINKING to SPEAKING, and sends the generated text to the TTS node.
        """
        # Only accept LLM output if we are actually waiting for it
        if self.state not in [ManagerState.THINKING, ManagerState.SPEAKING]:
            return

        # Only log the transition if it's the very first chunk
        if self.state == ManagerState.THINKING:
            self.get_logger().info("First chunk received of a response. Switching to SPEAKING.")
            self.state = ManagerState.SPEAKING

        self.tts_pub.publish(msg)

    def on_tts_done(self, msg):
        """
        Triggers when the TTS node has finished speaking.
        Transitions from SPEAKING to IDLE, and resets the state to be ready for the next interaction.
        """
        if self.state == ManagerState.SPEAKING:
            self.get_logger().info("Interaction Complete. Returning to Waiting for explicit follow-up or timeout.")
            self.state = ManagerState.WAITING_FOR_FOLLOW_UP

    def on_follow_up_timeout(self, msg):
        """
        Triggers explicitly when the audio node reports the follow-up window has closed.
        """
        if self.state == ManagerState.WAITING_FOR_FOLLOW_UP and msg.data == True:
            self.get_logger().info("Received timeout signal from audio node. Returning to IDLE.")
            self.state = ManagerState.IDLE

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

if __name__ == '__main__':
    main()