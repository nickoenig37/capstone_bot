#!/bin/bash
# Diagnostic script to check dataset recorder configuration

echo "=== Dataset Recorder Diagnostics ==="
echo ""

# Source the workspace
source /home/koener/Documents/Capstone_Bot/capstone_bot/ros2_ws/install/setup.bash

echo "1. Checking installed YAML config:"
YAML_PATH=$(ros2 pkg prefix stereo_usb_cam_setup)/share/stereo_usb_cam_setup/config/bringup_recording_config.yaml
if [ -f "$YAML_PATH" ]; then
    echo "   ✓ Found: $YAML_PATH"
    echo ""
    echo "   Dataset recorder parameters:"
    grep -A 20 "^dataset_recorder_node:" "$YAML_PATH" | head -25
else
    echo "   ✗ YAML not found at: $YAML_PATH"
fi

echo ""
echo "2. Checking active topics:"
echo "   Expected topics:"
echo "     - /camera/left/image_raw"
echo "     - /camera/right/image_raw"
echo "     - /camera/camera/color/image_raw"
echo "     - /camera/camera/aligned_depth_to_color/image_raw"
echo ""
echo "   Active camera topics:"
ros2 topic list | grep -E "(camera|image)" | grep -E "(left|right|color|depth)" | head -15

echo ""
echo "3. Checking if nodes are running:"
ros2 node list | grep -E "(dual_camera|dataset_recorder|realsense)" || echo "   No relevant nodes running"

echo ""
echo "=== To test the recorder ==="
echo "Run both launch files in separate terminals:"
echo ""
echo "Terminal 1:"
echo "  source install/setup.bash"
echo "  ros2 launch stereo_usb_cam_setup bringup.launch.py"
echo ""
echo "Terminal 2:"
echo "  source install/setup.bash"
echo "  ros2 launch stereo_usb_cam_setup dataset_bringup.launch.py"
echo ""
echo "Watch for '✓ Receiving' messages from the recorder to confirm topic subscriptions."
echo "Data will be saved to: ~/Documents/Capstone_Bot/capstone_bot/ros2_ws/dataset/"
