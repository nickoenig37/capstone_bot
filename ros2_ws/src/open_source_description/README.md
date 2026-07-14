# Open Source Description

This package provides the open-source frame variant of the robot description. It mirrors the main description package, but uses the alternate URDF and mesh set that matches the open-source model.

## Quick Start

After building and sourcing the ROS 2 workspace, launch the Gazebo scene with:

```bash
ros2 launch open_source_description gazebo.launch.py
```

To pause the simulation at startup:

```bash
ros2 launch open_source_description gazebo.launch.py pause:=true
```

## Launch Arguments

The launch file supports the same pose and simulation arguments as the main robot description package:

- `use_sim_time`
- `x_pose`
- `y_pose`
- `z_pose`

## Package Contents

- `launch/`: Gazebo launch files.
- `urdf/`: alternate robot description files.
- `config/`: package configuration.
- `meshes/`: mesh assets for the open-source frame.
