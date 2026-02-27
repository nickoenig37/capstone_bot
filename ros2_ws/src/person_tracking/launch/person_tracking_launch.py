"""Launch file for the person_tracking_node."""

import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    pkg_dir = get_package_share_directory('person_tracking')
    default_params = os.path.join(pkg_dir, 'config',
                                  'person_tracking_params.yaml')

    return LaunchDescription([
        DeclareLaunchArgument(
            'params_file',
            default_value=default_params,
            description='Full path to the parameter YAML file'),

        Node(
            package='person_tracking',
            executable='person_tracking_node',
            name='person_tracking_node',
            output='screen',
            parameters=[LaunchConfiguration('params_file')],
        ),
    ])
