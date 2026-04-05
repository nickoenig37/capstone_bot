"""Launch the person tracker, head controller, body walk, and servo hub together."""

import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    workspace_src = '/home/waddle/capstone_bot/ros2_ws/src'

    person_params = os.path.join(
        workspace_src,
        'person_tracking',
        'config',
        'person_tracking_params.yaml',
    )
    head_params = os.path.join(
        workspace_src,
        'head_control',
        'config',
        'head_control_params.yaml',
    )
    onnx_model = os.path.join(
        workspace_src,
        'waddle',
        'waddle',
        'config',
        'model',
        'WADDLE_BEST_ONNX_333.onnx',
    )
    duck_config = os.path.join(
        workspace_src,
        'waddle',
        'waddle',
        'config',
        'duck_config',
        'duck_config.json',
    )
    polynomial_coefficients = os.path.join(
        workspace_src,
        'waddle',
        'waddle',
        'config',
        'model',
        'polynomial_coefficients.pkl',
    )
    emotes = os.path.join(workspace_src, 'waddle', 'waddle', 'config', 'emotes')
    sounds = os.path.join(workspace_src, 'waddle', 'waddle', 'config', 'sounds')

    return LaunchDescription([
        DeclareLaunchArgument(
            'person_params_file',
            default_value=person_params,
            description='Person tracking parameter file',
        ),
        DeclareLaunchArgument(
            'head_params_file',
            default_value=head_params,
            description='Head controller parameter file',
        ),
        DeclareLaunchArgument(
            'onnx_model_path',
            default_value=onnx_model,
            description='Walking policy ONNX model',
        ),
        DeclareLaunchArgument(
            'duck_config_path',
            default_value=duck_config,
            description='Waddle duck config JSON',
        ),
        DeclareLaunchArgument(
            'polynomial_coefficients_path',
            default_value=polynomial_coefficients,
            description='Walking polynomial coefficients',
        ),
        DeclareLaunchArgument(
            'emotes_path',
            default_value=emotes,
            description='Walking emotes directory',
        ),
        DeclareLaunchArgument(
            'sounds_path',
            default_value=sounds,
            description='Walking sounds directory',
        ),
        DeclareLaunchArgument(
            'serial_port',
            default_value='/dev/ttyACM0',
            description='Feetech serial device',
        ),
        DeclareLaunchArgument(
            'baudrate',
            default_value='1000000',
            description='Serial baudrate',
        ),
        DeclareLaunchArgument(
            'control_freq',
            default_value='50.0',
            description='Walking loop frequency',
        ),
        DeclareLaunchArgument(
            'feedback_rate',
            default_value='20.0',
            description='Joint-state feedback frequency for the servo hub',
        ),
        DeclareLaunchArgument(
            'walk_commands',
            default_value='true',
            description='Enable Xbox walking commands for the copied body walk node',
        ),
        Node(
            package='person_tracking',
            executable='person_tracking_node',
            name='person_tracking_node',
            output='screen',
            parameters=[LaunchConfiguration('person_params_file')],
        ),
        Node(
            package='head_control',
            executable='head_controller_node',
            name='head_controller_node',
            output='screen',
            parameters=[LaunchConfiguration('head_params_file')],
        ),
        Node(
            package='waddle_parallel_workflow',
            executable='servo_hub_node',
            name='servo_hub_node',
            output='screen',
            parameters=[{
                'serial_port': LaunchConfiguration('serial_port'),
                'baudrate': LaunchConfiguration('baudrate'),
                'duck_config_path': LaunchConfiguration('duck_config_path'),
                'feedback_rate': LaunchConfiguration('feedback_rate'),
            }],
        ),
        Node(
            package='waddle_parallel_workflow',
            executable='body_walk_node',
            name='body_walk_node',
            output='screen',
            parameters=[{
                'onnx_model_path': LaunchConfiguration('onnx_model_path'),
                'duck_config_path': LaunchConfiguration('duck_config_path'),
                'polynomial_coefficients_path': LaunchConfiguration('polynomial_coefficients_path'),
                'emotes_path': LaunchConfiguration('emotes_path'),
                'sounds_path': LaunchConfiguration('sounds_path'),
                'control_freq': LaunchConfiguration('control_freq'),
                'commands': LaunchConfiguration('walk_commands'),
            }],
        ),
    ])