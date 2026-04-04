# Head Control — Waddle Robot

ROS 2 package that drives the robot's head servos so it **makes eye contact** with the person detected by `person_tracking`. Uses PID visual servoing and talks to the Feetech STS3215 bus servos via [rustypot](https://github.com/pollen-robotics/rustypot) — the same library used by `rustypot_position_hwi.py` and `walk.py`.

## Joint limits to use:
Head Yaw (Side-To-Side):
* [-1.257, 1.257] radians = [-72°, 72°]
  - This is left-right symmetric
Head Pitch (Up/Down):
* `neck_pitch` safe range: [-0.784, 0.436] radians = [-45°, 25°]
  - Looking down = -45°, looking up = 25°

## Architecture

```
┌──────────────────┐   /person_tracking_node/head_offset   ┌───────────────────┐
│  person_tracking │ ─────────────────────────────────────► │  head_controller  │
│       node       │   /person_tracking_node/tracking_active│       node        │
└──────────────────┘                                        │   (PID control)   │
                                                            └─────────┬─────────┘
                                                                      │
                                                          /head/joint_commands
                                                          (sensor_msgs/JointState)
                                                                      │
                         /head/manual_command                         ▼
  Xbox controller  ───────────────────────────► ┌───────────────────────────────┐
   (or any source)                              │     servo_interface_node      │
                                                │  (rustypot ↔ STS3215 bus)    │
                                                └───────────────────────────────┘
                                                        │           ▲
                                                   write pos    read pos
                                                        ▼           │
                                                  ┌─────────────────┐
                                                  │  Physical Head  │
                                                  │  Servos (×4)    │
                                                  └─────────────────┘
```

## Nodes

### `head_controller_node`

PID visual servoing controller. Converts the normalised head offset from `person_tracking` into joint-angle commands.

**Modes** (published on `~/mode`):

| Mode | Description |
|------|-------------|
| `tracking` | PID drives head yaw/pitch to centre the detected person in the camera frame |
| `manual` | External override (e.g. Xbox controller) — highest priority |
| `idle` | No target and no manual input — head slowly returns to neutral |

**Priority:** Manual > Tracking > Idle. Manual override auto-expires after `manual_override_timeout` seconds of inactivity, then tracking (or idle) resumes.

### `servo_interface_node`

Low-level hardware driver. Receives joint commands in **radians**, clamps to mechanical limits, and writes to the Feetech servo bus via `rustypot`. Since rustypot works natively in **radians** (same as `rustypot_position_hwi.py`), no degree/raw-unit conversion is needed. Also reads back actual positions at `feedback_rate` Hz.

## Hardware — Head Servo Map
Taken from the Xbox Controller values- limits slightly different from `waddle.urdf`

| Joint | Servo ID | Axis | Safe Range (rad) | Safe Range (deg) |
|-------|----------|------|-------------------|-------------------|
| `neck_pitch` | 30 | Up/Down (base) | [-0.784, 0.436] | [-45°, 25°] |
| `head_pitch` | 31 | Up/Down (fine) | [-0.78, 0.30] | [-45°, 17°] |
| `head_yaw` | 32 | Left/Right | [-1.257, 1.257] | [-72°, 72°] |
| `head_roll` | 33 | Side tilt | [-0.50, 0.50] | [-29°, 29°] |

Kinematic chain: `neck_pitch → head_pitch → head_yaw → head_roll → camera`

The controller currently drives **`head_yaw`** (horizontal) and **`neck_pitch`** (vertical). `head_pitch` and `head_roll` can be added later for finer control or cosmetic tilts.

Serial bus: `/dev/ttyACM0` at 1 Mbaud (Feetech STS3215 protocol).

## Topics

### Subscribed

| Topic | Type | Node | Description |
|-------|------|------|-------------|
| `/person_tracking_node/head_offset` | `geometry_msgs/Point` | head_controller | Normalised (x, y) offset, z = bbox area |
| `/person_tracking_node/tracking_active` | `std_msgs/Bool` | head_controller | Whether a person is tracked |
| `/head/manual_command` | `geometry_msgs/Point` | head_controller | Xbox manual override (x = yaw, y = pitch, both [-1, 1]) |
| `/head/joint_commands` | `sensor_msgs/JointState` | servo_interface | Target positions in radians |

### Published

| Topic | Type | Node | Description |
|-------|------|------|-------------|
| `/head/joint_commands` | `sensor_msgs/JointState` | head_controller | Commanded joint positions (rad) |
| `/head/joint_states` | `sensor_msgs/JointState` | servo_interface | Actual servo positions (rad) |
| `/head_controller_node/mode` | `std_msgs/String` | head_controller | `tracking`, `manual`, or `idle` |

## Parameters

See [`config/head_control_params.yaml`](config/head_control_params.yaml) for the full list with comments.

### Head Controller

| Parameter | Default | Description |
|-----------|---------|-------------|
| `yaw_kp` | `1.0` | P gain for yaw PID |
| `yaw_ki` | `0.0` | I gain (start at 0) |
| `yaw_kd` | `0.05` | D gain (damping) |
| `yaw_max_velocity` | `0.65` | Max yaw speed (rad/s) |
| `pitch_kp` | `0.8` | P gain for pitch PID |
| `pitch_ki` | `0.0` | I gain (start at 0) |
| `pitch_kd` | `0.05` | D gain |
| `pitch_max_velocity` | `0.50` | Max pitch speed (rad/s) |
| `control_rate` | `30.0` | Control loop frequency (Hz) |
| `deadzone` | `0.05` | Ignore offsets below this |
| `return_to_center_speed` | `0.08` | How fast head returns to neutral (rad/s) |
| `manual_override_timeout` | `0.5` | Seconds before manual mode expires |
| `invert_yaw` | `true` | Flip yaw direction |
| `invert_pitch` | `false` | Flip pitch direction |

### Servo Interface

| Parameter | Default | Description |
|-----------|---------|-------------|
| `serial_port` | `/dev/ttyACM0` | Feetech serial device |
| `baudrate` | `1000000` | Serial baud rate |
| `servo_kp` | `32` | P gain (same default as `rustypot_position_hwi.py`) |
| `servo_kd` | `0` | D gain (same default as `rustypot_position_hwi.py`) |
| `feedback_rate` | `20.0` | Position read-back rate (Hz) |
| `shutdown_return_duration_sec` | `6.0` | Time to ramp head back to center on node shutdown |
| `shutdown_return_rate_hz` | `25.0` | Interpolation rate used during shutdown center ramp |

## Quick Start

```bash
# 1. rustypot should already be installed (same dependency as walk.py)
#    If not: pip install rustypot

# 2. Build
cd ~/capstone_bot/ros2_ws
colcon build --packages-select head_control --symlink-install

# 3. Source
source install/setup.bash

# 4. Run (both nodes via launch file)
ros2 launch head_control head_control_launch.py

# Or run nodes individually
ros2 run head_control servo_interface_node
ros2 run head_control head_controller_node
```

## Testing Step by Step

### Step 1 — Test servo interface alone

Make sure the servo controller board is connected and powered.

```bash
# Terminal 1: Start the servo interface
ros2 run head_control servo_interface_node

# Terminal 2: Command a small yaw movement (0.2 rad ≈ 11°)
ros2 topic pub --once /head/joint_commands sensor_msgs/msg/JointState \
  "{name: ['head_yaw'], position: [0.2]}"

# Command it back to center
ros2 topic pub --once /head/joint_commands sensor_msgs/msg/JointState \
  "{name: ['head_yaw'], position: [0.0]}"

# Read current positions
ros2 topic echo /head/joint_states
```

### Step 2 — Test full pipeline (person tracking → head control)

```bash
# Terminal 1: Person tracking (camera must be connected)
ros2 launch person_tracking person_tracking_launch.py

# Terminal 2: Head control (servo board must be connected)
ros2 launch head_control head_control_launch.py

# Terminal 3: Monitor
ros2 topic echo /head_controller_node/mode
ros2 topic echo /person_tracking_node/head_offset
ros2 topic echo /head/joint_commands
```

### Step 3 — Test manual override

```bash
# Simulate Xbox manual command (yaw right, pitch up)
ros2 topic pub --once /head/manual_command geometry_msgs/msg/Point \
  "{x: 0.5, y: -0.3, z: 0.0}"
```

## PID Tuning Guide

### 1. Start P-only

Set `Ki=0`, `Kd=0` in the YAML or live:

```bash
ros2 param set /head_controller_node yaw_kp 0.8
ros2 param set /head_controller_node yaw_ki 0.0
ros2 param set /head_controller_node yaw_kd 0.0
```

Stand in front of the camera and move side to side. The head should follow you.

- **Head doesn't move enough** → increase `kp`
- **Head oscillates (jitters back and forth)** → decrease `kp`

### 2. Add D (damping)

```bash
ros2 param set /head_controller_node yaw_kd 0.05
```

- Smooths out overshooting
- Increase if oscillating, decrease if motion feels sluggish

### 3. Add I (only if needed)

```bash
ros2 param set /head_controller_node yaw_ki 0.01
```

- Eliminates steady-state error (head stops just short of target)
- Keep very small — too much causes windup oscillation

### 4. Fix wrong direction

If the head moves **away** from the person instead of towards them:

```bash
# Flip yaw direction
ros2 param set /head_controller_node invert_yaw false

# Flip pitch direction
ros2 param set /head_controller_node invert_pitch true
```

Then update the YAML once you find the right combination.

## Xbox Controller Integration

The `head_controller_node` listens on `/head/manual_command` for a `geometry_msgs/Point`:
- `x` ∈ [-1, 1] → maps to yaw joint limits
- `y` ∈ [-1, 1] → maps to pitch joint limits

**To integrate with an Xbox controller ROS 2 node**, publish joystick values to that topic. When the joystick is active, manual mode takes priority over tracking. When the joystick is released, tracking auto-resumes after `manual_override_timeout` seconds (default 0.5 s).

### How the existing `walk.py` handles head control

The standalone `walk.py` (non-ROS) handles head servos by adding Xbox commands as **additive offsets** on top of the RL walking policy output:
```python
head_motor_targets = self.last_commands[3:] + self.motor_targets[5:9]
```

**⚠ Important:** The `servo_interface_node` and `walk.py` both open the serial bus — they **cannot run simultaneously**. Use one or the other:

| Scenario | Head Control Source |
|----------|-------------------|
| `walk.py` running (standalone) | Xbox → `walk.py` directly (existing behaviour) |
| ROS 2 nodes only | `person_tracking` → `head_controller` → `servo_interface` |
| Future unified approach | `walk.py` becomes a ROS 2 node that subscribes to `/head/joint_commands` |

For a non-destructive test workflow that keeps the existing packages intact and lets walking and tracking run in parallel, use [`waddle_parallel_workflow`](../waddle_parallel_workflow/README.md). It adds a single servo hub that owns the bus and bridges the walking policy into ROS topics.

## Design Notes

### Why PID velocity control?

The camera is mounted inside the moving head. Every servo actuation shifts the camera's coordinate frame. This creates a **closed-loop visual servoing** problem:

1. `person_tracking` publishes pixel error (normalised to [-1, 1])
2. The PID outputs an angular *velocity* (rad/s), not a position
3. Velocity is integrated to produce a position increment
4. As the head moves toward the target, the error shrinks, velocity decreases, and the head decelerates smoothly
5. At the target, error ≈ 0, velocity ≈ 0 → head holds position

### Why only `head_yaw` + `neck_pitch`?

These two joints cover the primary tracking axes (horizontal pan + vertical tilt). Adding `head_pitch` for fine vertical control or `head_roll` for cosmetic tilts is straightforward — just extend the PID to more axes and add entries to the `JointState` message.
