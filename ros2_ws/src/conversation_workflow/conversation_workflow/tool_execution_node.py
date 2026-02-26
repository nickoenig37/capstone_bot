#!/usr/bin/env python3

import time
import json
import rclpy
from rclpy.action import ActionServer
from rclpy.node import Node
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
        self.get_logger().info("Tool Execution Node Ready.")

    def execute_callback(self, goal_handle):
        """
        Callback to execute the requested tool.
        """
        tool_name = goal_handle.request.tool_name
        args = json.loads(goal_handle.request.tool_args)
        
        self.get_logger().info(f"Executing: {tool_name} with {args}")

        # Execute your specific hardware/blocking logic here
        if tool_name == "play_song":
            time.sleep(5) # Replace with subprocess audio play
        elif tool_name == "run_emote":
            time.sleep(3) # Replace with servo logic
        elif tool_name == "exit_conversation":
            pass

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