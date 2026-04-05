# Waddle Parallel Workflow

This package is a non-destructive integration layer for testing two behaviors at the same time:

- the walking policy from waddle
- the person-tracking head controller from head_control

It keeps the original packages intact. The difference is that this package introduces a single hardware owner for the Feetech bus so the walking process and the head-tracking process can run in parallel without both opening /dev/ttyACM0.

## What This Workflow Is Doing

This workflow keeps the walking policy and the person-tracking head controller separate, but routes both into one final hardware writer.

- `person_tracking` finds the person and publishes head error.
- `head_controller_node` converts that error into head joint targets.
- `body_walk_node` runs the walking policy and still keeps the original walk behaviors such as emotes, pause, sound, projector, and head/body command generation.
- `servo_hub_node` is the only node that opens the Feetech serial bus and writes the final servo commands.

The main idea is that walking always stays on, while the head can be owned by either the walking stack or the tracking stack.

## Quick Answer: Is there a toggle?

Yes. The walk wrapper uses the Xbox RB button to toggle head ownership between walk and tracking.

- walking and head tracking run at the same time
- body_walk_node publishes the full walk command set plus body/head helper topics
- head_controller_node publishes tracking head targets
- servo_hub_node merges both and writes one final command set to hardware

In other words: body control is always on, while head ownership switches between walk and tracking.

Important note: the old Y-button head-control behavior inside the walking controller still exists in the walking stack. RB is the integration-level toggle in this workflow that decides whether the hub prefers walk head values or tracking head values.

## Xbox Controls

These are the controls that matter in the integrated workflow:

| Button | Effect in this workflow |
|--------|--------------------------|
| `RB` | Toggle head ownership between `walk` and `track` |
| `X` | Toggle emotes active/inactive |
| `A` | Pause / unpause walking |
| `B` | Play a random sound |
| `D-pad up` | Trigger `neck_dance` when emotes are active, otherwise adjust phase frequency |
| `D-pad down` | Trigger `tilt_head` when emotes are active, otherwise adjust phase frequency |
| `D-pad left` | Trigger sleep when emotes are active, otherwise toggle blinking |
| `D-pad right` | Trigger `shake_head` when emotes are active, otherwise toggle projector |
| `LB` | Increase walk phase frequency while held |

The Y button still exists in the underlying walking controller, but in this integration you should use RB as the mode switch.

## Architecture

```mermaid
flowchart TD
  L[parallel_workflow.launch.py] --> PT[person_tracking_node]
  L --> HC[head_controller_node]
  L --> BW[body_walk_node]
  L --> SH[servo_hub_node]

  PT -- "/person_tracking_node/head_offset" --> HC
  PT -- "/person_tracking_node/tracking_active" --> HC

  HC -- "/head/joint_commands (head targets)" --> SH
  BW -- "/walk/joint_commands (full walk targets)" --> SH
  BW -- "/walk/head_mode (RB toggle)" --> SH
  BW -- "/walk/emote_active" --> SH

  SH -- "merge body + head" --> HWI[full-body HWI]
  HWI -- "only serial writer" --> BUS[/dev/ttyACM0 bus]
  BUS --> SERVOS[all servos]

  SH -- "/robot/joint_states" --> BW
  SH -- "/head/joint_states" --> HC

  OLD1[head_control servo_interface_node] -. "not launched here" .-> BUS
  OLD2[waddle walk_node direct bus mode] -. "not launched here" .-> BUS
```

What is copied here:

- a ROS wrapper around the existing walking policy that publishes body joint commands instead of writing to the bus directly
- a servo hub node that owns the serial port and merges body + head commands
- a launch file that starts the head tracker, the walking policy, and the servo hub together

What this updates at runtime:

- person_tracking updates visual target error topics
- head_controller_node updates desired head joint targets
- body_walk_node updates the walk command cache and the head ownership mode
- servo_hub_node updates physical servos with the merged command

What is not modified:

- the existing person_tracking package
- the existing head_control package
- the existing waddle package

## Topics

### Published by the walking wrapper

- `/walk/joint_commands` - full walk command set, including the walk-owned head posture
- `/walk/body_joint_commands` - body-only subset for debugging/compatibility
- `/walk/head_joint_commands` - head-only subset for debugging/compatibility
- `/walk/head_mode` - `walk` or `track`, toggled by Xbox RB
- `/walk/emote_active` - `true` while a walk emote is playing
- `/walk/request_emote` - request a named walk emote from ROS
- `/walk/request_picture` - request picture feedback
- `/walk/request_party_time` - request party-time behavior
- `/walk/request_sleep` - request sleep behavior
- `/walk/emote_finished` - published when a requested emote completes

### Published by person tracking / head control

- `/person_tracking_node/head_offset`
- `/person_tracking_node/tracking_active`
- `/head/joint_commands`

### Published by the servo hub

- `/robot/joint_states` - merged body + head feedback
- `/head/joint_states` - head subset for compatibility

## Step-by-Step Guide

### 1. Start the workflow

```bash
cd ~/capstone_bot/ros2_ws
colcon build --packages-select waddle_parallel_workflow --symlink-install
source install/setup.bash
ros2 launch waddle_parallel_workflow parallel_workflow.launch.py
```

### 2. Person tracking starts publishing head error

The camera node detects the person and publishes normalized head offset to the head controller.

### 3. Head controller turns error into head targets

`head_controller_node` computes the desired head joint commands using its velocity limits and PID settings.

### 4. Walking runs in parallel

`body_walk_node` keeps the RL walking policy active and still allows emotes, pause, sound, and other walk-side behaviors.

### 5. Servo hub decides what actually reaches the motors

`servo_hub_node` applies the ownership rule:

- `walk` mode means the walking stack owns the head joints.
- `track` mode means the tracking stack owns `neck_pitch` and `head_yaw`.
- emotes temporarily override tracking.
- mode changes pass through the same standing pose used by `turn_on.py` so the body stays balanced during tracking.
- the interpolation into and out of that pose is intentionally slower than the old direct handoff.

### 6. RB swaps head ownership

Pressing `RB` flips the integrated head mode between `walk` and `track` without stopping the gait.

### 7. Emotes still work

When emotes are active, the walking stack keeps generating emote poses and the hub lets those override tracking until the emote ends.

## Control Arbitration (How commands are combined)

servo_hub_node keeps two latest command caches:

- latest full walk command from /walk/joint_commands
- latest head command from /head/joint_commands

On each hub cycle, it builds one final joint dictionary and sends that to hardware.

- leg joints always come from the walk cache
- head joints come from the walk cache in `walk` mode
- head joints come from the tracking cache for `neck_pitch` and `head_yaw` in `track` mode
- walk emotes override tracking while they are active
- Xbox RB on the walk side flips the hub between `walk` and `track` head ownership without stopping the body gait

So there is no conflict between walking and tracking in this setup, as long as only the hub is writing to the serial bus.

## What Is Preserved From walk.py

These behaviors are still carried over in the integrated workflow:

- policy inference and gait generation
- emote request handling
- emote overwrite behavior inside the walking loop
- sleep / picture / party-time request flow
- pause / unpause
- sound playback
- projector and blinking behavior when enabled in duck config
- Xbox-based body command generation
- phase-frequency adjustments while emotes are not active

## Preserved vs Not Preserved

| Area | Preserved in body_walk_node workflow? | Notes |
|------|---------------------------------------|-------|
| RL policy inference and gait loop | Yes | Same RLWalk path, wrapped by ROS node |
| IMU / foot contacts observation path | Yes | RLWalk still reads sensor components |
| Eyes, projector, sounds, antennas behavior | Yes | Still instantiated through duck config features |
| Emote generation and overwrite in walk loop | Yes | Same emote manager path inside RLWalk |
| ROS emote request topics (`/walk/request_*`) | Yes | Re-exposed by body_walk_node |
| Emote completion notification (`/walk/emote_finished`) | Yes | Published when active emote ends |
| Direct serial write from walk.py | No | Replaced by servo_hub single-writer path |
| Head ownership fixed to walk.py | No | Hub can switch head ownership to tracking |
| Head-only shutdown ramp from servo_interface_node | Not yet | Hub now holds the last pose and leaves torque enabled, but it still does not mirror the old head-only shutdown ramp as a separate layer |
| Head-only clamp logic from servo_interface_node | Not yet | Tracking safety still depends on head_controller limits |

## What Is Still Different

These are the main differences versus the original single-process walk.py path:

- walk.py is no longer the direct serial writer
- the hub now decides whether the head comes from walk or tracking
- mode switches now move through the turn-on standing pose instead of jumping directly between walk and tracking targets
- the old `servo_interface_node` head-only clamp logic is not yet copied into the hub as a separate safety layer
- the walking controller still has its original Y-button head-control behavior, but the integration-level head ownership swap is RB

## Why this exists

The original waddle.walk process and the original head_control/servo_interface_node both talk directly to the same Feetech bus. That is fine when they run alone, but not when they run together. The servo hub in this package is the single owner of the bus, so the rest of the system can remain separate ROS nodes.

## Build

```bash
cd ~/capstone_bot/ros2_ws
colcon build --packages-select waddle_parallel_workflow --symlink-install
source install/setup.bash
```

## Run the demo workflow

```bash
ros2 launch waddle_parallel_workflow parallel_workflow.launch.py
```

Optional overrides:

```bash
ros2 launch waddle_parallel_workflow parallel_workflow.launch.py \
  serial_port:=/dev/ttyACM0 \
  walk_commands:=false \
  control_freq:=50.0 \
  feedback_rate:=20.0
```

## What should not be launched in this test

- ros2 run head_control servo_interface_node
- ros2 run waddle walk_node

Those are the original direct-to-bus writers. This workflow replaces them with the shared `servo_hub_node`.

## Notes

- `walk_commands:=false` is the simplest starting point because the walking wrapper does not need an Xbox controller just to verify that walking and tracking can coexist.
- If you want to use Xbox walking control later, turn `walk_commands` back on after you confirm the shared bus workflow is stable.