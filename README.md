# Capstone Bot

This repository contains the software, setup notes, and support assets for the Waddle capstone robot. It is intentionally split into a few independent subsystems rather than a single monolith:

- `initial_setup/` documents hardware bring-up for the Jetson, servos, microphone, pin configuration, and other low-level peripherals.
- `Open_Duck_Mini_Runtime/` contains the runtime used for robot control, sensing, and walking on the Raspberry Pi side.
- `ros2_ws/` is the ROS 2 workspace with the robot description, conversation workflow, and Waddle ROS packages.
- `stereo_depth_pipeline/` is a separate stereo depth research pipeline used for depth learning experiments.

If you are new to the repo, start with the subsystem you are trying to run instead of reading everything in order.

## Recommended Reading Order

1. Hardware bring-up: `initial_setup/pin_configuration`, `initial_setup/servos`, `initial_setup/microphone`.
2. Runtime install and validation: `Open_Duck_Mini_Runtime/README.md`.
3. ROS 2 build and launch flow: `ros2_ws/building_packages.md` and `ros2_ws/src/conversation_workflow/how_to_run.md`.
4. Simulation and URDF packages: `ros2_ws/src/robot_description/README.md` and `ros2_ws/src/open_source_description/README.md`.
5. Experimental research code: `stereo_depth_pipeline/README.md`.

## Repo Map

| Path | Purpose |
| --- | --- |
| `initial_setup/` | Jetson and robot hardware setup notes, pin overlays, servo setup, microphone setup, and peripheral test scripts. |
| `Open_Duck_Mini_Runtime/` | Python runtime for motor control, IMU reading, controller input, audio, camera, and walking policies. |
| `ros2_ws/src/conversation_workflow/` | ROS 2 speech stack with audio capture, VAD/STT, LLM, TTS, and orchestration nodes. |
| `ros2_ws/src/robot_description/` | Robot description package for the main Waddle URDF and Gazebo launch files. |
| `ros2_ws/src/open_source_description/` | Alternate description package for the open-source frame variant and Gazebo launch files. |
| `ros2_ws/src/waddle/` | ROS 2 package that holds the Waddle Python components, setup helpers, and tutorial notes. |
| `stereo_depth_pipeline/` | Stereo depth training and inference pipeline, separate from the core runtime. |

## Core Environments

The repo is used across more than one machine. The main environments are:

- Jetson Orin Nano: hardware configuration, GPIO pinmux, microphones, and ROS 2 integration.
- Raspberry Pi 5 / Zero 2 W: robot runtime, controller input, IMU, motors, and walking policy execution.
- Development laptop: ROS 2 workspace builds, simulation, documentation, and offline research work.

## Common Commands

Create a Python virtual environment:

```bash
python -m venv venv
```

Activate it on Linux or macOS:

```bash
source venv/bin/activate
```

Inspect Jetson pin configuration:

```bash
sudo /opt/nvidia/jetson-io/jetson-io.py
```

Build a ROS package inside `ros2_ws`:

```bash
colcon build --packages-select <package_name>
```

Source the ROS workspace after building:

```bash
source install/setup.bash
```

## What This Repo Enables

At a high level, the software here supports three robot workflows:

- Hardware bring-up and validation: configure pins, verify servos, confirm audio and IMU access, and pair the controller.
- Runtime execution: bring up the motor controller, read sensors, stream audio, and run the walking policy.
- Interaction and simulation: launch the conversation stack, visualize descriptions in Gazebo, and test subsystems in isolation.

## Notes For New Contributors

- Keep hardware-specific instructions in the relevant setup folder rather than adding them to the top-level README.
- Prefer documenting the actual command that works on the robot, including the working directory it should be run from.
- When adding a new subsystem, add a short README or update this index so future readers know where it lives.
