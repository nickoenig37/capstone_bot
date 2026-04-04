# Person Tracking — Waddle Robot

ROS 2 node that uses **YOLOv8n-Pose** to detect the closest person and direct the robot's attention to their head/eyes. Designed for the **Jetson Orin Nano**.

## Documentation Package

For a full simple explanation of all implemented features, see:

- [docs/FUNCTIONALITY_GUIDE.md](docs/FUNCTIONALITY_GUIDE.md)

## How It Works

1. **Capture** — Reads frames from a USB camera via OpenCV.
2. **Detect** — Runs YOLOv8n-Pose inference to find all people with full-body bounding boxes and 17 COCO pose keypoints.
3. **Select target** — Picks the person with the **largest bounding-box area** (proxy for closest).
4. **Track** — Uses IoU matching across frames so the target stays locked even when other people appear.
5. **Attention point** — Extracts the head/eye position from pose keypoints (eye midpoint → nose → ear midpoint → bbox top-center fallback chain).
6. **Publish** — Outputs a normalised `(x, y)` offset of the attention point from camera centre, ready to drive pan/tilt servos.

### State Machine

| State | Description |
|-------|-------------|
| `SEARCHING` | No target — selects the largest bounding box |
| `TRACKING` | Locked on — follows the target via IoU matching |
| `LOST` | Target disappeared — attempts reacquisition, then starts scan behavior if still lost |

## Published Topics

| Topic | Type | Description |
|-------|------|-------------|
| `~/head_offset` | `geometry_msgs/Point` | `x`: horizontal offset [-1, 1], `y`: vertical offset [-1, 1], `z`: bbox area |
| `~/tracking_active` | `std_msgs/Bool` | `True` while actively tracking a person |
| `~/state` | `std_msgs/String` | Current state: `searching`, `tracking`, or `lost` |
| `~/annotated_image` | `sensor_msgs/Image` | Debug visualisation with boxes, keypoints, and attention line |

## Parameters

See `config/person_tracking_params.yaml` for the full list. Key ones:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `camera_index` | `0` | `/dev/video<N>` index |
| `model_path` | `yolov8n-pose.pt` | YOLOv8 Pose weights (auto-downloads) |
| `confidence_threshold` | `0.5` | Min detection confidence |
| `iou_threshold` | `0.3` | Min IoU to keep tracking same person |
| `lost_timeout` | `1.0` | Seconds before giving up on a lost target |
| `device` | `""` (auto) | `"cpu"`, `"0"` for CUDA GPU 0 |
| `publish_annotated_image` | `true` | Set `false` in production |

## Quick Start

```bash
# 1. Install Python dependencies (in your venv)
pip install ultralytics opencv-python "numpy<2"

# 2. Build
cd ~/capstone_bot/ros2_ws
colcon build --packages-select person_tracking --symlink-install

# 3. Source and run
source install/setup.bash
ros2 launch person_tracking person_tracking_launch.py

# Or run the node directly
ros2 run person_tracking person_tracking_node

# With custom parameters
ros2 run person_tracking person_tracking_node --ros-args \
  -p camera_index:=0 \
  -p confidence_threshold:=0.4 \
  -p device:="0"
```

## Viewing the Debug Image

```bash
# In another terminal
ros2 run rqt_image_view rqt_image_view
# Then select /person_tracking_node/annotated_image
```

## Monitoring Topics

```bash
# Head offset (for servo control)
ros2 topic echo /person_tracking_node/head_offset

# Tracking state
ros2 topic echo /person_tracking_node/state
```

## Jetson Orin Nano Performance Tips

- **TensorRT export** for best inference speed:
  ```python
  from ultralytics import YOLO
  model = YOLO('yolov8n-pose.pt')
  model.export(format='engine', half=True, imgsz=640)
  ```
  Then set `model_path: "yolov8n-pose.engine"` in the config.
- Reduce `frame_width`/`frame_height` to 320×240 if FPS is too low.
- Set `publish_annotated_image: false` in production to eliminate the visualisation overhead.

---

## Design Notes (Pan/Tilt Control Loop)

Because the camera is mounted inside the moving head, every time the neck servos actuate the entire coordinate frame shifts. This is a classic closed-loop visual servoing problem — mapping **pixel error to joint velocity**, not static pixels to absolute angles.

1. **Calculate error** — subtract the attention-point coordinate from the camera centre (e.g. 320, 240 for 640×480).
2. **Pan (X axis)** — feed horizontal pixel error into the pan servo PID.
3. **Tilt (Y axis)** — feed vertical pixel error into the tilt servo PID.
4. **Actuation** — as the motors move the head towards the target, the person's face drifts towards the camera centre, the error approaches zero, and the head smoothly decelerates to maintain eye contact.

The `~/head_offset` topic publishes exactly this normalised error vector, ready for a downstream PID controller node.