from launch import LaunchDescription
from launch_ros.actions import Node

def generate_launch_description():
    return LaunchDescription([
        Node(
            package='conversation_workflow',
            executable='wake_word_node',
            name='wake_word_node',
            output='screen'
        ),
        Node(
            package='conversation_workflow',
            executable='stt_node',
            name='stt_node',
            output='screen'
        ),
        Node(
            package='conversation_workflow',
            executable='llm_node',
            name='llm_node',
            output='screen'
        ),
        Node(
            package='conversation_workflow',
            executable='tts_node',
            name='tts_node',
            output='screen'
        ),
        Node(
            package='conversation_workflow',
            executable='conversation_manager_node',
            name='conversation_manager_node',
            output='screen'
        ),
    ])