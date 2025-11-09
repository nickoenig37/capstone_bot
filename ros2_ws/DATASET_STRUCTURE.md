# Dataset Recording Structure

## Overview
The dataset recorder now organizes data in a two-level hierarchy:
1. **Run-level folder** (timestamp when recording started)
2. **Frame-level folders** (sequential index for each captured frame)

## Directory Structure

```
dataset/
├── 20251103_223045/          # Run started at 2025-11-03 22:30:45 UTC
│   ├── 000001/               # First frame
│   │   ├── left.jpg          # Left USB camera image
│   │   ├── right.jpg         # Right USB camera image
│   │   ├── color.jpg         # RealSense color image
│   │   ├── depth.png         # RealSense aligned depth (16-bit PNG)
│   │   └── meta.txt          # Frame metadata with timestamps
│   ├── 000002/               # Second frame
│   │   ├── left.jpg
│   │   ├── right.jpg
│   │   ├── color.jpg
│   │   ├── depth.png
│   │   └── meta.txt
│   ├── 000003/               # Third frame
│   │   └── ...
│   └── ...
├── 20251103_224512/          # Different recording run
│   ├── 000001/
│   │   └── ...
│   └── ...
└── ...
```

## File Details

### Images
- **left.jpg** / **right.jpg**: BGR8 JPEG from USB cameras (quality: 95)
- **color.jpg**: BGR8 JPEG from RealSense (quality: 95)
- **depth.png**: 16-bit PNG depth in millimeters (compression: 3)

### Metadata (meta.txt)
Each frame folder contains `meta.txt` with:
```
Timestamp (UTC): 2025-11-03T22:30:46.123456Z
Frame index: 1
Frame folder: 000001
Left stamp (ns): 1730674246123456789
Right stamp (ns): 1730674246123457890
Color stamp (ns): 1730674246123458901
Depth stamp (ns): 1730674246123459012
```

## Frame Naming
- Frames are numbered sequentially starting from `000001`
- Each run starts fresh at `000001`
- Zero-padded to 6 digits (supports up to 999,999 frames per run)

## Recording Parameters
Configure in `config/bringup_recording_config.yaml`:
- `capture_period_sec`: Time between frames (default: 1.0 second)
- `sync_time_slop`: Max allowed timestamp difference between topics (default: 0.1s)
- `dataset_dir`: Base directory for all runs (default: "dataset")

## Usage

### Start Recording
```bash
# Terminal 1: Start cameras
ros2 launch stereo_usb_cam_setup bringup.launch.py

# Terminal 2: Start recorder
ros2 launch stereo_usb_cam_setup dataset_bringup.launch.py
```

### Stop Recording
- Press Ctrl+C in Terminal 2
- Each recording session creates a new timestamped run folder

### Find Your Data
```bash
# Latest run
ls -lt ~/Documents/Capstone_Bot/capstone_bot/ros2_ws/dataset/ | head -5

# Count frames in a run
ls ~/Documents/Capstone_Bot/capstone_bot/ros2_ws/dataset/20251103_223045/ | wc -l

# View a frame
ls ~/Documents/Capstone_Bot/capstone_bot/ros2_ws/dataset/20251103_223045/000001/
```

## Expected Performance
- **Capture rate**: 1 frame/second (configurable)
- **Synchronization**: All 4 images captured within 0.1s of each other
- **Warmup**: 1 second delay before first frame
- **Storage**: ~500KB per frame (varies with scene complexity)

## Troubleshooting

### No frames saved
1. Check topics are publishing: `ros2 topic list | grep camera`
2. Check node logs for "✓ Receiving" messages
3. Increase `sync_time_slop` to 0.2-0.3 if timestamps are too spread out

### Missing cameras
- Verify `bringup.launch.py` is running for RealSense + dual cameras
- Check `/dev/cam_left` and `/dev/cam_right` exist

### Frames skip numbers
- Normal if synchronization fails for that frame
- Check buffer_size and sync_time_slop parameters
