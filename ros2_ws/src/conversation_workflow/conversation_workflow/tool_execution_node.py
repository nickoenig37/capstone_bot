#!/usr/bin/env python3

import random
import os
import subprocess
import json
import rclpy
from rclpy.action import ActionServer
from rclpy.node import Node
from std_msgs.msg import String
from std_msgs.msg import Empty
from ament_index_python import get_package_share_directory
from conversation_workflow.action import ExecuteToolCall

SONG_PLAY_DURATION_SEC = 30    # Set this to a duration if wanted
HARDCODED_SONG_FILENAME = None # Set this to something if a specific song is wanted

class ToolExecutionNode(Node):
    """
    A ROS2 Node that executes tools based on requests from the Conversation Manager.
    It listens for action goals containing the tool name and arguments, executes the
    corresponding logic, and returns a success status when done.
    """
    def __init__(self):
        super().__init__('tool_execution_node')
        self._action_server = ActionServer(
            self,
            ExecuteToolCall,
            'execute_tool_call',
            self.execute_callback
        )
        self._walk_emote_pub = self.create_publisher(String, '/walk/request_emote', 10)
        self._sound_pub = self.create_publisher(String, '/walk/request_sound', 10)
        self._picture_pub = self.create_publisher(Empty, '/walk/request_picture', 10)
        self._party_pub = self.create_publisher(Empty, '/walk/request_party_time', 10)
        self._sleep_pub = self.create_publisher(String, '/walk/request_sleep', 10)

        # Load songs to play
        try:
            pkg_share = get_package_share_directory('conversation_workflow')
            self.songs_dir = os.path.join(pkg_share, 'assets', 'songs')
            self.song_files = {}
            for f in os.listdir(self.songs_dir):
                if f.endswith('.wav'):
                    song_name = os.path.splitext(f)[0]  # Get the filename without extension
                    self.song_files[song_name] = os.path.join(self.songs_dir, f)
            
            if not self.song_files:
                self.get_logger().warn("Warning: No .wav files found in the 'songs' directory.")
        except Exception as e:
            self.get_logger().error(f"Failed to load songs directory: {e}")
            self.song_files = []
            self.songs_dir = ""

        self.get_logger().info("Tool Execution Node Ready.")

    def _extract_emote_name(self, args: dict) -> str:
        """
        Extract an emote name from tool args using common key variants.
        This is in case the LLM chooses a different key for the emote name
        than what was specified.
        """
        for key in ("emote", "emote_name", "name"):
            value = args.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ""

    def _extract_song_name(self, args: dict) -> str:
        """
        Extract a song name from tool args using common key variants.
        This is in case the LLM chooses a different key for the song name
        than what was specified.
        """
        for key in ("song", "song_name", "name"):
            value = args.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ""

    def execute_callback(self, goal_handle):
        """
        Callback to execute the requested tool.
        """
        tool_name = goal_handle.request.tool_name
        args = json.loads(goal_handle.request.tool_args)
        
        self.get_logger().info(f"Executing: {tool_name} with {args}")

        # Specify the behaviour for each tool based on the tool name
        if tool_name == "play_song":
            song_name = self._extract_song_name(args)
            if not song_name:
                goal_handle.abort()
                result = ExecuteToolCall.Result()
                result.success = False
                result.message = "No song was specified in tool_args."
                return result

            # If hardcoded song is set, choose that song, otherwise choose a random song
            if HARDCODED_SONG_FILENAME:
                song_to_play = os.path.join(self.songs_dir, HARDCODED_SONG_FILENAME)
            else:
                song_to_play = self.song_files.get(song_name)

            if not os.path.isfile(song_to_play):
                goal_handle.abort()
                result = ExecuteToolCall.Result()
                result.success = False
                result.message = f"Song not found: {song_to_play}."
                return result

            self.get_logger().info(f"Playing song: {song_to_play}")

            # Play audio synchronously but cap playback length.
            try:
                if SONG_PLAY_DURATION_SEC:
                    subprocess.run(
                        ['aplay', '-q', song_to_play],
                        check=True,
                        timeout=SONG_PLAY_DURATION_SEC
                    )
                else:
                    subprocess.run(
                        ['aplay', '-q', song_to_play],
                        check=True
                    )
            except subprocess.TimeoutExpired:
                self.get_logger().info(
                    f"Stopped song after {SONG_PLAY_DURATION_SEC} seconds (playback cap)."
                )
            except subprocess.CalledProcessError as e:
                self.get_logger().error(f"Audio playback failed: {e}")
                goal_handle.abort()
                result.success = False
                result.message = "Audio playback failed."
                return result
        elif tool_name == "run_emote":
            emote_name = self._extract_emote_name(args)
            if not emote_name:
                goal_handle.abort()
                result = ExecuteToolCall.Result()
                result.success = False
                result.message = "Missing emote name in tool_args."
                return result

            emote_msg = String()
            emote_msg.data = emote_name
            self._walk_emote_pub.publish(emote_msg)
            self.get_logger().info(f"Requested walk emote: {emote_name}")
        elif tool_name == "take_picture":
            picture_msg = Empty()
            self._picture_pub.publish(picture_msg)

            self.get_logger().info("Requested picture to be taken.")
        elif tool_name == "party_time":
            party_msg = Empty()
            self._party_pub.publish(party_msg)

            self.get_logger().info("Requested party time.")

            song_to_play = self.song_files.get("staying_alive")
            subprocess.run(
                ['aplay', '-q', song_to_play],
                check=True
            )
        elif tool_name == "sleep":
            sleep_msg = String()
            sleep_msg.data = "start_sleep"
            self._sleep_pub.publish(sleep_msg)

            self.get_logger().info("Requested sleep.")

        # Mark the action as successfully completed
        goal_handle.succeed()
        
        result = ExecuteToolCall.Result()
        result.success = True
        result.message = f"{tool_name} completed."
        return result

def main(args=None):
    rclpy.init(args=args)
    node = ToolExecutionNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()