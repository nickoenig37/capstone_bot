## Building ROS Packages
- Each package under `src` is a different ROS package. To build and test one of them specifically:
1. Run the following to build the package in the `ros2_ws` directory:

```bash
colcon build --packages-select <package_name>
```

2. Run the following for ROS to be able to identify the built package:

```bash
source install/setup.bash
```

3. Run the following to activate a node from the package

```bash
ros2 run <package_name> <node_name>
```

## Common ROS commands to run
- Listing current active nodes:

```bash
ros2 node list
```