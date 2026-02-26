#!/usr/bin/env python3

import json
import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from conversation_workflow.components.LLM.LLM import LLM

class LLMNode(Node):
    """
    A ROS2 Node that handles the "Thinking Phase".
    This node receives user queries, and uses an LLM to generate responses.
    
    Communication Pattern:
    1. Subscribes to '/waddle/llm_input' (String) -> Receives user query.
    2. Calls Ollama API (via Component).
    3. Publishes to '/waddle/llm_output' (String) -> Sends AI response.
    """
    def __init__(self):
        super().__init__('llm_node')
        
        self.get_logger().info("--- Initializing LLM Node ---")
        
        # Setup LLM engine
        self.llm = LLM()
        
        # Subscribe to user queries
        self.subscription = self.create_subscription(
            String,
            '/waddle/llm_input',
            self.generate_callback,
            10
        )
        
        # Publish LLM responses to /waddle/llm_output of type String, and for incoming tool calls
        self.response_publisher = self.create_publisher(String, '/waddle/llm_output', 10)
        self.tool_publisher = self.create_publisher(String, '/waddle/pending_tool', 10)
        
        self.get_logger().info("LLM Node Ready. Connected to Ollama.")

    def generate_callback(self, msg):
        """
        Triggered when a new user query arrives, calling the LLM to generate a response.
        """
        user_text = msg.data
        if not user_text:
            return

        self.get_logger().info(f"Thinking about: '{user_text}'")
        pending_tool = None

        # Call the LLM to generate a response, and process the streamed responses as they arrive
        for chunk in self.llm.generate_response(user_text):
            if isinstance(chunk, dict):
                if chunk["type"] == "text":
                    out_msg = String()
                    out_msg.data = chunk["content"]
                    self.response_publisher.publish(out_msg)
                elif chunk["type"] == "tool":
                    pending_tool = chunk
            else:
                # Handle error strings yielded by the exception block in LLM.py
                out_msg = String()
                out_msg.data = chunk
                self.response_publisher.publish(out_msg)

        # Notify other nodes that response is finished with an <EOF> string
        end_msg = String()
        end_msg.data = "<EOF>"
        self.response_publisher.publish(end_msg)

        # If a tool was triggered, send it to the manager to queue it
        if pending_tool:
            tool_msg = String()
            tool_msg.data = json.dumps(pending_tool)
            self.tool_publisher.publish(tool_msg)

def main(args=None):
    rclpy.init(args=args)
    node = LLMNode()
    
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