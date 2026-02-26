from launch import LaunchDescription
from launch_ros.actions import Node

def generate_launch_description():
    return LaunchDescription([
        Node(
            package='conversation_workflow',
            executable='audio_capture_node.py',
            name='audio_capture_node',
            output='screen'
        ),
        Node(
            package='conversation_workflow',
            executable='stt_node.py',
            name='stt_node',
            output='screen'
        ),
        Node(
            package='conversation_workflow',
            executable='llm_node.py',
            name='llm_node',
            output='screen'
        ),
        Node(
            package='conversation_workflow',
            executable='tts_node.py',
            name='tts_node',
            output='screen'
        ),
        Node(
            package='conversation_workflow',
            executable='tool_execution_node.py',
            name='tool_execution_node',
            output='screen'
        ),
        Node(
            package='conversation_workflow',
            executable='conversation_manager_node.py',
            name='conversation_manager_node',
            output='screen'
        ),
    ])