# Conversation Workflow

This package brings up the robot speech stack. The launch file starts the audio capture, speech-to-text, LLM, text-to-speech, and conversation manager nodes together.

## Build And Launch

From the `ros2_ws` directory:

```bash
colcon build --packages-select conversation_workflow
source install/setup.bash
ros2 launch conversation_workflow conversation_workflow.launch.py
```

## What Launches

The main launch file starts these nodes:

- `audio_capture_node`
- `stt_node`
- `llm_node`
- `tts_node`
- `conversation_manager_node`

## Manual Testing

Trigger speech capture and VAD/STT:

```bash
ros2 service call /listen_for_speech std_srvs/srv/Trigger {}
```

Send a text message to the speech output node:

```bash
ros2 topic pub /waddle/speak std_msgs/msg/String "data: 'Hello, I am Waddle.'" --once
```

Send a prompt to the LLM input topic:

```bash
ros2 topic pub /waddle/llm_input std_msgs/msg/String "data: 'Who is the president of the United States?'" --once
```

## Notes

- Make sure the audio hardware is configured before launching this package.
- If the microphone or speaker path is misconfigured, the launch file may start successfully but the conversation flow will stall later in the pipeline.
