# Building ROS Packages

Each folder under `ros2_ws/src/` is its own ROS 2 package. Build from the workspace root:

```bash
colcon build
```

To build only one package:

```bash
colcon build --packages-select <package_name>
```

After building, source the workspace so ROS can see the installed packages:

```bash
source install/setup.bash
```

Run a node from a built package with:

```bash
ros2 run <package_name> <node_name>
```

Launch files are started with:

```bash
ros2 launch <package_name> <launch_file>.launch.py
```

## Common Commands

List active nodes:

```bash
ros2 node list
```

List launch arguments or inspect a package with the ROS 2 CLI as needed. If you are rebuilding frequently, clean only the package that changed instead of deleting the whole workspace.
