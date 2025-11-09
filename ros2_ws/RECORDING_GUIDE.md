# Dataset Recorder - Quick Start Guide

## ✅ What Changed

The dataset recorder now organizes data in a **two-level hierarchy**:

### Old Structure (flat)
```
dataset/
  ├── 20251103_223427_931472/  # Each frame was a separate folder
  │   ├── left.jpg
  │   ├── right.jpg
  │   ├── color.jpg
  │   ├── depth.png
  │   └── meta.txt
  ├── 20251103_223428_916178/
  └── ...
```

### New Structure (hierarchical)
```
dataset/
  ├── 20251103_223045/          # Recording session timestamp
  │   ├── 000001/               # Frame 1
  │   │   ├── left.jpg
  │   │   ├── right.jpg
  │   │   ├── color.jpg
  │   │   ├── depth.png
  │   │   └── meta.txt
  │   ├── 000002/               # Frame 2
  │   │   ├── ...
  │   └── ...
  ├── 20251103_224530/          # Different recording session
  │   ├── 000001/
  │   └── ...
  └── ...
```

## 🎯 Benefits

1. **Organized by session**: Each recording run gets its own timestamped folder
2. **Sequential frame indexing**: Frames numbered 000001, 000002, etc. within each run
3. **Easy to find**: Latest run is the newest folder in `dataset/`
4. **Clean separation**: Multiple recording sessions don't mix together

## 🚀 Quick Start

### 1. Start the cameras
```bash
cd ~/Documents/Capstone_Bot/capstone_bot/ros2_ws
source install/setup.bash
ros2 launch stereo_usb_cam_setup bringup.launch.py
```

### 2. Start recording (in a new terminal)
```bash
cd ~/Documents/Capstone_Bot/capstone_bot/ros2_ws
source install/setup.bash
ros2 launch stereo_usb_cam_setup dataset_bringup.launch.py
```

You should see:
```
[dataset_recorder_node]: Recording session started: 20251103_223045
[dataset_recorder_node]: Saving to '.../dataset/20251103_223045' every 1.0s
[dataset_recorder_node]: ✓ Receiving left images on /camera/left/image_raw
[dataset_recorder_node]: ✓ Receiving right images on /camera/right/image_raw
[dataset_recorder_node]: ✓ Receiving color images on /camera/camera/color/image_raw
[dataset_recorder_node]: ✓ Receiving depth images on /camera/camera/aligned_depth_to_color/image_raw
[dataset_recorder_node]: Saved frame 000001 → .../dataset/20251103_223045/000001
[dataset_recorder_node]: Saved frame 000002 → .../dataset/20251103_223045/000002
```

### 3. Stop recording
Press `Ctrl+C` in the recorder terminal

### 4. View your data
```bash
./view_dataset_structure.sh
```

## 📊 Frame Contents

Each numbered frame folder contains:
- **left.jpg**: Left USB camera (BGR8, JPEG quality 95)
- **right.jpg**: Right USB camera (BGR8, JPEG quality 95)
- **color.jpg**: RealSense RGB (BGR8, JPEG quality 95)
- **depth.png**: RealSense aligned depth (16-bit, millimeters, PNG compression 3)
- **meta.txt**: Frame metadata including all timestamps

## ⚙️ Configuration

Edit `config/bringup_recording_config.yaml`:

```yaml
dataset_recorder_node:
  ros__parameters:
    dataset_dir: "dataset"        # Base directory
    capture_period_sec: 1.0       # Time between frames (1 Hz = 1 frame/sec)
    sync_time_slop: 0.1           # Max timestamp difference (seconds)
    buffer_size: 120              # Frames to buffer per topic
```

## 🔧 Troubleshooting

### No frames being saved
```bash
# Check if topics are publishing
ros2 topic hz /camera/left/image_raw
ros2 topic hz /camera/camera/color/image_raw

# Check recorder logs
# Look for "✓ Receiving" messages and "Saved frame" messages
```

### Warning: "No synchronized set found"
- Increase `sync_time_slop` to 0.2 or 0.3 in the YAML
- Increase `buffer_size` to 200
- Rebuild: `colcon build --packages-select stereo_usb_cam_setup`

### Cameras not detected
```bash
# Check USB cameras
ls -l /dev/cam_left /dev/cam_right

# Check RealSense
rs-enumerate-devices
```

## 📁 File Locations

- **Code**: `ros2_ws/src/Mono_Duo_Depth/stereo_usb_cam_setup/`
- **Config**: `config/bringup_recording_config.yaml`
- **Data**: `ros2_ws/dataset/YYYYMMDD_HHMMSS/NNNNNN/`
- **Docs**: `ros2_ws/DATASET_STRUCTURE.md` (detailed reference)

## 💡 Tips

- Each new launch creates a new run folder (timestamped)
- Frame numbers always start at 000001 for each run
- One frame captured every 1 second by default
- All 4 images synchronized within 0.1 seconds
- ~500KB per frame (depends on scene complexity)
