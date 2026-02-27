"""Launch file for head_control — servo interface + PID controller."""

import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    pkg_dir = get_package_share_directory('head_control')
    default_params = os.path.join(pkg_dir, 'config',
                                  'head_control_params.yaml')

    params_arg = DeclareLaunchArgument(
        'params_file',
        default_value=default_params,
        description='Full path to the head_control parameter YAML file')

    servo_interface = Node(
        package='head_control',
        executable='servo_interface_node',
        name='servo_interface_node',
        output='screen',
        parameters=[LaunchConfiguration('params_file')],
    )

    head_controller = Node(
        package='head_control',
        executable='head_controller_node',
        name='head_controller_node',
        output='screen',
        parameters=[LaunchConfiguration('params_file')],
    )

    return LaunchDescription([
        params_arg,
        servo_interface,
        head_controller,
    ])
