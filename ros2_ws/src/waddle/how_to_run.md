# How to run the robot walk

## Running the raw file
1. cd into `~/capstone_bot/ros2_ws/src/waddle/waddle`
2. Run the following command to start the walk. Specify a different ONNX file or pkl file if needed

```
python walk.py --onnx_model_path ./config/model/WADDLE_BEST_ONNX_333.onnx
```

## Running the ROS package
1. cd into `~/capstone_bot/ros2_ws`
2. Run the following commands to build the package and start the walk. Specify a different ONNX file or pkl file if needed

```
colcon build --packages-select waddle
source install/setup.bash
ros2 run waddle walk_node --ros-args -p onnx_model_path:=/home/waddle/capstone_bot/ros2_ws/src/waddle/waddle/config/model/WADDLE_BEST_ONNX_333.onnx
```