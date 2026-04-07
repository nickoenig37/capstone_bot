#!/usr/bin/env python3

import json
import os
import random
import subprocess
from enum import Enum, auto
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from std_msgs.msg import Bool, String, Float32
from ament_index_python import get_package_share_directory

from conversation_workflow.action import ExecuteToolCall

class ManagerState(Enum):
    IDLE = auto()
    LISTENING = auto()
    THINKING = auto()
    SPEAKING = auto()
    EXECUTING_ACTION = auto()
    WAITING_FOR_FOLLOW_UP = auto()

class ConversationManagerNode(Node):
    def __init__(self):
        super().__init__('conversation_manager_node')
        self.get_logger().info("--- Initializing Conversation Manager ---")
        self.state = ManagerState.IDLE
        self.pending_tool_call = None
        self.is_timeout_closing_speech = False
        self.is_tool_completion_speech = False
        self.sound_volume = 0.5
        self.enable_conversation = False
        self.no_tool_tts_neutral_emote_chance = 0.30
        self.neutral_emote_options = [
            "neutral/neck_dance",
            "neutral/retract_head",
            "neutral/squat",
            "neutral/squat_wiggle",
            "neutral/sway_head",
            "neutral/tilt_head",
            "neutral/wiggle"
        ]

        # Short lines used when the user does not provide a follow-up in time.
        self.timeout_follow_up_lines = [
            "I didn't hear anything else. Say my name if you want to talk again.",
            "Seems like you're no longer here. See you soon!",
            "Did you sneak away? Just say my name when you're back!",
            "I no longer hear anything. Say my name if you wanna chat again."
            "I haven't heard from you in a bit so I think you left. Say my name to wake me up!",
            "Silence detected! Say my name to turn my chatterbox back on.",
            "Did my audio sensors miss something? Just say my name to restart.",
            "I'm only hearing crickets! Say my name to bring the noise back.",
            "My microphones aren't picking up any sound! Say my name when you're ready to talk.",
            "It got awfully quiet all of a sudden! Just say my name to keep chatting."
        ]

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
        self.create_subscription(String, '/waddle/pending_tool', self.on_pending_tool_call, 10)     # Pending Tool: When the LLM has triggered a tool that the manager must start execution
        self.create_subscription(Float32, '/walk/sound_volume', self.on_sound_volume, 10)
        self.create_subscription(Bool, '/walk/EnableConversation', self.on_enable_conversation, 10)

        # --- Define the outputs, the publishers/services that the Manager uses ---
        self.llm_pub = self.create_publisher(String, '/waddle/llm_input', 10)                       # LLM Input: To send text that the human said to the LLM node
        self.tts_pub = self.create_publisher(String, '/waddle/speak', 10)                           # TTS Input: To send generated text from the LLM to the TTS node
        self.interrupt_speech_pub = self.create_publisher(Bool, '/waddle/interrupt_speech', 10)     # Speech Interrupt: To force TTS to stop immediately
        self.end_pub = self.create_publisher(Bool, '/waddle/end_conversation', 10)                  # End Conversation: To signal to the audio node to listen for the wake word
        self.ready_pub = self.create_publisher(Bool, '/waddle/ready_for_follow_up', 10)             # Ready for Follow-up: To signal to the audio node to listen for follow up
        self.walk_emote_pub = self.create_publisher(String, '/walk/request_emote', 10)              # Walk Emote: Request a body emote from the walk node
        self.tool_client = ActionClient(self, ExecuteToolCall, 'execute_tool_call')                 # Tool Execution: To send tool calls to the execution node

        self.get_logger().info("Manager Ready. State: IDLE")

    def on_sound_volume(self, msg: Float32):
        self.sound_volume = max(0.0, min(5.0, float(msg.data)))

    def on_enable_conversation(self, msg: Bool):
        was_enabled = self.enable_conversation
        self.enable_conversation = bool(msg.data)

        if was_enabled != self.enable_conversation:
            self.get_logger().info(f"EnableConversation updated: {self.enable_conversation}")

        # If conversation gets disabled while active, force a clean reset so wake-word flow is blocked.
        if not self.enable_conversation and self.state != ManagerState.IDLE:
            self.get_logger().info("EnableConversation set to False. Resetting workflow to IDLE.")
            self.state = ManagerState.IDLE
            self.pending_tool_call = None
            self.is_timeout_closing_speech = False
            self.is_tool_completion_speech = False

            interrupt_msg = Bool()
            interrupt_msg.data = True
            self.interrupt_speech_pub.publish(interrupt_msg)

            end_msg = Bool()
            end_msg.data = True
            self.end_pub.publish(end_msg)

    # --- Event Handlers ---
    def on_wake_detected(self, msg):
        """
        Triggers when the wake word is detected from the wake word node.
        Transitions the state from IDLE to LISTENING and plays a random bootup sound.
        """
        if not self.enable_conversation:
            self.get_logger().info("Wake detected but EnableConversation is False. Ignoring wake event.")
            return

        # If we are already doing something, ignore the wake word. This prevents the robot from triggering itself while talking.
        if self.state != ManagerState.IDLE:
            return

        self.get_logger().info("WAKE DETECTED. Playing sound and switching to LISTENING state.")
        self.state = ManagerState.LISTENING

        # Play a random bootup sound to indicate the robot is now listening for user input
        if self.bootup_files:
            sound_to_play = random.choice(self.bootup_files)
            environment = os.environ.copy()
            environment.update({"AUDIODRIVER": "alsa", "AUDIODEV": "hw:APE,0"})
            subprocess.run(
                ['play', '-q', '-v', f'{self.sound_volume}', sound_to_play, 'channels', '2', 'rate', '48k'],
                env=environment,
                check=True
            )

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

    def on_pending_tool_call(self, msg):
        """
        Stores the tool call to be executed after speech completes.
        """
        if not self.enable_conversation:
            return

        self.pending_tool_call = json.loads(msg.data)
        self.get_logger().info(f"Queued tool call: {self.pending_tool_call['name']}")

    def on_tts_done(self, msg):
        """
        Triggers when the TTS node has finished speaking.
        Transitions from SPEAKING to IDLE, and resets the state to be ready for the next interaction.
        """
        if self.state == ManagerState.SPEAKING:
            if self.is_timeout_closing_speech:
                self.get_logger().info("Timeout follow-up line finished. Returning to IDLE.")
                self.is_timeout_closing_speech = False
                self.state = ManagerState.IDLE

                # Command the audio node to resume wake-word listening only after this line finishes.
                end_msg = Bool()
                end_msg.data = True
                self.end_pub.publish(end_msg)
                return

            # If there was a tool call associated with the LLM response, execute it right after tts is done
            if self.pending_tool_call:
                tool_name = self.pending_tool_call.get("name")
                
                # Intercept the exit command locally
                if tool_name == "exit_conversation":
                    self.get_logger().info("Exit command received. Terminating conversation.")
                    self.state = ManagerState.IDLE
                    self.pending_tool_call = None
                    
                    # Command the audio node to drop everything and listen for the wake word
                    end_msg = Bool()
                    end_msg.data = True
                    self.end_pub.publish(end_msg)
                    return

                # Otherwise, it's another action. Send it to the Action Server.
                self.state = ManagerState.EXECUTING_ACTION
                self.send_tool_call(self.pending_tool_call)
                self.pending_tool_call = None 
                return

            self.get_logger().info("Interaction Complete. Returning to Waiting for explicit follow-up or timeout.")

            # If no tool call was requested, occasionally add a neutral emote for extra expressiveness.
            if not self.is_tool_completion_speech and self.neutral_emote_options and random.random() < self.no_tool_tts_neutral_emote_chance:
                emote_msg = String()
                emote_msg.data = random.choice(self.neutral_emote_options)
                self.walk_emote_pub.publish(emote_msg)
                self.get_logger().info(f"No tool call this turn. Requested random neutral emote: {emote_msg.data}")

            # Clear one-shot marker after handling post-TTS behavior.
            self.is_tool_completion_speech = False

            self.state = ManagerState.WAITING_FOR_FOLLOW_UP

            # Broadcast to the audio node that it can start listening
            ready_msg = Bool()
            ready_msg.data = True
            self.ready_pub.publish(ready_msg)

    def on_follow_up_timeout(self, msg):
        """
        Triggers explicitly when the audio node reports the follow-up window has closed.
        """
        if self.state == ManagerState.WAITING_FOR_FOLLOW_UP and msg.data == True:
            timeout_line = random.choice(self.timeout_follow_up_lines)
            self.get_logger().info("Received timeout signal from audio node. Speaking timeout follow-up line.")
            self.is_timeout_closing_speech = True
            self.state = ManagerState.SPEAKING

            speak_msg = String()
            speak_msg.data = timeout_line
            self.tts_pub.publish(speak_msg)

            eof_msg = String()
            eof_msg.data = "<EOF>"
            self.tts_pub.publish(eof_msg)

    def send_tool_call(self, tool_data):
        """
        Sends the requested tool to the execution node.
        """
        if not self.tool_client.wait_for_server(timeout_sec=2.0):
            self.get_logger().error("Tool execution server not available!")
            self.state = ManagerState.WAITING_FOR_FOLLOW_UP
            return

        # Send the tool call as a goal to the ExecuteToolCall action server
        goal_msg = ExecuteToolCall.Goal()
        goal_msg.tool_name = tool_data.get("name")
        goal_msg.tool_args = json.dumps(tool_data.get("args", {}))

        self.get_logger().info(f"Sending goal to Action Server: {goal_msg.tool_name}")
        
        # Set up callbacks for goal response and result
        self._send_goal_future = self.tool_client.send_goal_async(goal_msg)
        self._send_goal_future.add_done_callback(self.goal_response_callback)

    def goal_response_callback(self, future):
        """
        Checks if the action node accepted the goal.
        """
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("Tool goal rejected by server.")
            self.state = ManagerState.WAITING_FOR_FOLLOW_UP
            return

        self._get_result_future = goal_handle.get_result_async()
        self._get_result_future.add_done_callback(self.get_result_callback)

    def get_result_callback(self, future):
        """
        Fires when the action node finishes the requested action.
        """
        result = future.result().result
        self.get_logger().info(f"Action Finished: {result.message}")

        # Speak the tool-provided completion line.
        # Publish <EOF> so the TTS node emits /waddle/speech_done when done speaking.
        completion_line = result.message if result.message else "Done."
        self.state = ManagerState.SPEAKING
        self.is_tool_completion_speech = True

        speak_msg = String()
        speak_msg.data = completion_line
        self.tts_pub.publish(speak_msg)

        eof_msg = String()
        eof_msg.data = "<EOF>"
        self.tts_pub.publish(eof_msg)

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