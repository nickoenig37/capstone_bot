cmake_minimum_required(VERSION 3.8)
project(conversation_workflow)

find_package(ament_cmake REQUIRED)
find_package(ament_cmake_python REQUIRED)
find_package(rosidl_default_generators REQUIRED)

install(PROGRAMS
  conversation_workflow/conversation_manager_node.py
  conversation_workflow/audio_capture_node.py
  conversation_workflow/stt_node.py
  conversation_workflow/llm_node.py
  conversation_workflow/tts_node.py
  conversation_workflow/tool_execution_node.py
  DESTINATION lib/${PROJECT_NAME}
)

install(FILES
  resource/${PROJECT_NAME}
  DESTINATION share/ament_index/resource_index/packages
)

install(FILES
  package.xml
  DESTINATION share/${PROJECT_NAME}
)

install(DIRECTORY
  launch
  DESTINATION share/${PROJECT_NAME}
)

install(FILES
  conversation_workflow/components/wake_word/waddle_wake_word.onnx
  DESTINATION share/${PROJECT_NAME}/components/wake_word
)

install(DIRECTORY
  conversation_workflow/assets/bootup_sounds
  DESTINATION share/${PROJECT_NAME}/assets
)

rosidl_generate_interfaces(${PROJECT_NAME}
  "srv/Transcribe.srv"
  "action/ExecuteToolCall.action"
)

install(DIRECTORY
  conversation_workflow/
  DESTINATION ${PYTHON_INSTALL_DIR}/${PROJECT_NAME}
  PATTERN "__pycache__" EXCLUDE
)

ament_export_dependencies(rosidl_default_runtime)

ament_package()
