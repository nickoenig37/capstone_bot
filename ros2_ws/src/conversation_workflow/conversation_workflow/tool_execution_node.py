#!/usr/bin/env python3

import os
import random
import subprocess
import time
import json
import rclpy
from rclpy.action import ActionServer
from rclpy.node import Node
from ament_index_python import get_package_share_directory
from conversation_workflow.action import ExecuteToolCall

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

        # Load songs to play
        try:
            pkg_share = get_package_share_directory('conversation_workflow')
            songs_dir = os.path.join(pkg_share, 'assets', 'songs')
            self.song_files = [os.path.join(songs_dir, f) for f in os.listdir(songs_dir) if f.endswith('.wav')]
            
            if not self.song_files:
                self.get_logger().warn("Warning: No .wav files found in the 'songs' directory.")
        except Exception as e:
            self.get_logger().error(f"Failed to load songs directory: {e}")
            self.song_files = []

        self.get_logger().info("Tool Execution Node Ready.")

    def execute_callback(self, goal_handle):
        """
        Callback to execute the requested tool.
        """
        tool_name = goal_handle.request.tool_name
        args = json.loads(goal_handle.request.tool_args)
        
        self.get_logger().info(f"Executing: {tool_name} with {args}")

        # Specify the behaviour for each tool based on the tool name
        if tool_name == "play_song":
            if not self.song_files:
                goal_handle.abort()
                result = ExecuteToolCall.Result()
                result.success = False
                result.message = "No songs available."
                return result

            # Pick a random song
            song_to_play = random.choice(self.song_files)
            self.get_logger().info(f"Playing song: {song_to_play}")

            # 3. Play the audio synchronously. This blocks the action thread until the song ends.
            try:
                subprocess.run(['aplay', '-q', song_to_play], check=True)
            except subprocess.CalledProcessError as e:
                self.get_logger().error(f"Audio playback failed: {e}")
                goal_handle.abort()
                result.success = False
                result.message = "Audio playback failed."
                return result
        elif tool_name == "run_emote":
            time.sleep(3) # Replace with servo logic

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