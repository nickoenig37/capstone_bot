## How to Run the Conversation Workflow Package
1. Go to the `ros2_ws` directory
2. Run the following commands:

```bash
colcon build --packages-select conversation_workflow
source install/setup.bash
ros2 launch conversation_workflow conversation_workflow.launch.py
```

## Testing the Conversation Workflow
- How to run the whole conversation workflow

```bash
ros2 launch conversation_workflow conversation_workflow.launch.py
```

- Trigger the VAD/STT node manually to have it immediately listen and convert speech to text:

```bash
ros2 service call /listen_for_speech std_srvs/srv/Trigger {}
```

- Trigger the TTS node manually to have it speak whatever you want it to say:

```bash
ros2 topic pub /waddle/speak std_msgs/msg/String "data: 'Hello, I am Waddle.'" --once
```

- Trigger the LLM node manually to have it generate a response based on your prompt:

```bash
ros2 topic pub /waddle/llm_input std_msgs/msg/String "data: 'Who is the president of the United States?'" --once
```