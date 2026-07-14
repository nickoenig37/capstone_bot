# Robot Description

This package contains the main Waddle URDF and Gazebo launch file for the robot. Use it when you want to visualize or spawn the main robot model in simulation.

## Quick Start

From a shell where the ROS 2 workspace has been built and sourced:

```bash
ros2 launch robot_description gazebo.launch.py
```

To start Gazebo paused:

```bash
ros2 launch robot_description gazebo.launch.py pause:=true
```

## Launch Arguments

The launch file accepts these spawn-time arguments:

- `use_sim_time`: use the simulation clock.
- `x_pose`: x position for the spawned robot.
- `y_pose`: y position for the spawned robot.
- `z_pose`: z height for the spawned robot.

## Package Contents

- `launch/`: Gazebo launch files.
- `urdf/`: the robot description model.
- `config/`: package-specific configuration files.
- `meshes/`: mesh assets used by the URDF.
