#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool
import pyaudio
import numpy as np
import os
import random
import subprocess
from collections import deque
from enum import Enum, auto
from ament_index_python.packages import get_package_share_directory

from conversation_workflow.srv import Transcribe 
from conversation_workflow.components.wake_word.wake_word import WakeWord
from conversation_workflow.components.voice_activity_detector.voice_activity_detector import VoiceActivityDetector

CHUNK_SIZE = 512                      # Number of audio samples per frame
RATE = 16000                          # Sample rate in Hz for the microphone input
PRE_WAKE_BUFFER_SEC = 5               # Amount of audio (in seconds) to keep in the ring buffer before wake word detection, to capture pre-wake context
MODEL_PATH = "waddle_wake_word.onnx"  # Default model filename for wake word detection
THRESHOLD = 0.25                      # Detection threshold for the wake word model

SILENCE_TIMEOUT = 2                     # Number of seconds of silence after wake word was just detected before VAD is terminated
SPEECH_TIMEOUT = 10                     # Number of seconds of continuous speech before VAD is terminated
FOLLOW_UP_TIMEOUT = 10                  # Number of seconds to wait for user's follow up after robot's response before needing wake word again
CHUNK_DURATION_SEC = CHUNK_SIZE / RATE  # Number of seconds each audio chunk runs for, used to track total speech/silence duration per chunk
CONVERSATION_SOUND_CHANCE = 0.5        # Probability of playing a random conversation sound when the user stops speaking

# Defines the different states of the Audio Capture Node
class AudioState(Enum):
    WAITING_FOR_WAKE = auto()
    RECORDING_SPEECH = auto()
    WAITING_FOR_STT = auto()
    WAITING_FOR_SYSTEM = auto()
    WAITING_FOR_FOLLOW_UP = auto()

class AudioCaptureNode(Node):
    """
    A ROS2 Node that captures audio from the microphone, detects a wake word, and then records the subsequent speech until silence is detected.
    It uses a state machine to manage the different stages of the interaction:
    - WAITING_FOR_WAKE: Continuously listens for the wake word. Maintains a ring buffer of recent audio to capture pre-wake context.
    - RECORDING_SPEECH: After wake word detection, continues to record audio and uses a Voice Activity Detector to determine when the user has stopped speaking.
    - WAITING_FOR_STT: After recording, waits for the STT service to process the audio before resetting to WAITING_FOR_WAKE.
    - WAITING_FOR_SYSTEM: After STT is complete, waits for the TTS service or tool call to finish executing before transitioning to WAITING_FOR_FOLLOW_UP.
    - WAITING_FOR_FOLLOW_UP: After TTS is complete, waits for a follow-up command before resetting to WAITING_FOR_WAKE.
    The node publishes a Boolean message to the /waddle/wake_detected topic when the wake word is detected,
    and it calls the 'transcribe_audio' service to send the recorded audio for transcription.
    """
    def __init__(self):
        super().__init__('audio_capture_node')
        
        # Finds the 'models' folder
        pkg_share = get_package_share_directory('conversation_workflow')
        model_path = os.path.join(pkg_share, 'components', 'wake_word', MODEL_PATH)

        # Load optional conversation sounds used between turns.
        sounds_dir = os.path.join(pkg_share, 'assets', 'conversation_sounds')
        try:
            self.conversation_sound_files = [
                os.path.join(sounds_dir, f)
                for f in os.listdir(sounds_dir)
                if f.endswith('.wav')
            ]
        except Exception as e:
            self.get_logger().warn(f"Could not load conversation sounds: {e}")
            self.conversation_sound_files = []

        # Initialize the wake word engine and the voice activity detector
        self.wake_engine = WakeWord(model_path=model_path)
        self.vad_engine = VoiceActivityDetector()

        # Initialize state machine to be in the WAITING_FOR_WAKE state, with an empty ring buffer and speech frames list
        self.state = AudioState.WAITING_FOR_WAKE
        maxlen = int((RATE / CHUNK_SIZE) * PRE_WAKE_BUFFER_SEC)
        self.ring_buffer = deque(maxlen=maxlen)
        self.speech_frames = []

        # Track durations while RECORDING_SPEECH
        self.speech_duration_sec = 0.0
        self.silence_duration_sec = 0.0
        self.follow_up_duration_sec = 0.0
        self.is_first_utterance_after_wake = False

        # Audio Stream
        self.p = pyaudio.PyAudio()
        self.stream = self.p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=RATE,
            input=True,
            frames_per_buffer=CHUNK_SIZE
        )

        # Publishers & Services
        self.wake_pub = self.create_publisher(Bool, '/waddle/wake_detected', 10)
        self.stt_client = self.create_client(Transcribe, 'transcribe_audio')
        self.timeout_pub = self.create_publisher(Bool, '/waddle/follow_up_timeout', 10)
        self.ready_sub = self.create_subscription(Bool, '/waddle/ready_for_follow_up', self.ready_callback, 10)
        self.end_sub = self.create_subscription(Bool, '/waddle/end_conversation', self.end_callback, 10)

        # Read the mic fast enough to prevent ALSA buffer overflows
        self.create_timer(0.01, self.audio_callback)
        self.get_logger().info("Audio Capture Node initialized. LISTENING...")

    def audio_callback(self):
        """
        The main loop that reads audio data, processes it, and checks for wake word detection and voice activity.
        It uses a non-blocking check to ensure it only processes audio when enough data is available
        """

        # A non-blocking check that returns early if there is no audio data in the stream
        if self.stream.get_read_available() < CHUNK_SIZE:
            return 

        # Read raw audio data from the microphone stream, and convert to a int16 numpy array
        data = self.stream.read(CHUNK_SIZE, exception_on_overflow=False)
        audio_int16 = np.frombuffer(data, dtype=np.int16)

        # If the node is waiting for the wake word, add audio to the ring buffer and check for wake word detection
        if self.state == AudioState.WAITING_FOR_WAKE:
            # Add the latest audio chunk to the ring buffer. This automatically discards old audio if the buffer is full
            self.ring_buffer.append(audio_int16)
            
            # Process the current audio chunk with the wake word engine to get a detection score
            score = self.wake_engine.process_audio_data(audio_int16)
            
            if score > THRESHOLD:
                self.get_logger().info(f"\nWAKE DETECTED (Score: {score:.2f})")
                
                # Snapshot the pre-wake audio buffer
                self.speech_frames = list(self.ring_buffer)
                
                # Transition to the RECORDING_SPEECH state to start capturing the user's speech after the wake word
                self.state = AudioState.RECORDING_SPEECH
                self.is_first_utterance_after_wake = True

                # Reset timers when recording speech starts
                self.speech_duration_sec = 0.0
                self.silence_duration_sec = 0.0
                
                # Tell Manager to play the bootup sound
                msg = Bool()
                msg.data = True
                self.wake_pub.publish(msg)
                self.wake_engine.reset()

        # If the node is currently recording speech, add audio to the speech frames and check for voice activity status
        elif self.state == AudioState.RECORDING_SPEECH:
            # Add the latest audio chunk to the speech frames list, which will be sent to the STT server once silence is detected
            self.speech_frames.append(audio_int16)

            # Increment the recording duration by how many seconds a chunk is
            self.speech_duration_sec += CHUNK_DURATION_SEC
            self.silence_duration_sec += CHUNK_DURATION_SEC

            # Process the current audio chunk with the VAD engine to determine if the user is still speaking or if silence has been detected
            status = self.vad_engine.process_chunk(audio_int16)

            # If user has stopped speaking, initiate STT request
            if status == "end":
                self.get_logger().info("Silence detected. Shipping audio to STT server...")
                self.send_to_stt()
                self.maybe_play_conversation_sound()
                self.is_first_utterance_after_wake = False
                self.state = AudioState.WAITING_FOR_STT

            # If user has not said anything for SILENCE_TIMEOUT seconds after saying the wake word, initiate STT request to avoid infinite recording
            elif status == "silence" and self.silence_duration_sec >= SILENCE_TIMEOUT:
                self.get_logger().info("Silence timeout reached. Shipping audio to STT server...")
                self.send_to_stt()
                self.maybe_play_conversation_sound()
                self.is_first_utterance_after_wake = False
                self.state = AudioState.WAITING_FOR_STT

            # If user has been speaking for SPEECH_TIMEOUT seconds without stopping, initiate STT request to avoid infinite recording
            elif self.speech_duration_sec >= SPEECH_TIMEOUT:
                self.get_logger().info("Speech timeout reached. Shipping audio to STT server...")
                self.send_to_stt()
                self.maybe_play_conversation_sound()
                self.is_first_utterance_after_wake = False
                self.state = AudioState.WAITING_FOR_STT

        # If the node has already spoken and is now waiting for the next response, listen until something is said or timeout is reached
        elif self.state == AudioState.WAITING_FOR_FOLLOW_UP:
            # Increment the recording duration by how many seconds a chunk is
            self.follow_up_duration_sec += CHUNK_DURATION_SEC
            
            # Use VAD to see if the user starts talking within the 10-second window
            status = self.vad_engine.process_chunk(audio_int16)
            
            # If speech was detected, transition back to RECORDING_SPEECH to capture the response
            if status == "speech" or status == "start":
                self.get_logger().info("Follow-up speech detected! Recording...")
                self.speech_frames.append(audio_int16)
                self.state = AudioState.RECORDING_SPEECH
                self.speech_duration_sec = 0.0
                self.silence_duration_sec = 0.0
            
            # If the user does not speak within the FOLLOW_UP_TIMEOUT window, reset back to needing a wake word
            elif self.follow_up_duration_sec >= FOLLOW_UP_TIMEOUT:
                self.get_logger().info("Follow-up timeout reached. Waiting for manager timeout response to finish.")

                # Explicitly tell the manager to stop waiting
                timeout_msg = Bool()
                timeout_msg.data = True
                self.timeout_pub.publish(timeout_msg)

                # Do not return to wake detection yet, otherwise wake-word transitions could happen
                # while the manager is speaking the timeout line.
                self.state = AudioState.WAITING_FOR_SYSTEM
                self.follow_up_duration_sec = 0.0
                self.ring_buffer.clear()
                self.speech_frames.clear()

        # If the node is waiting for the STT or TTS server to respond, do nothing with the audio data but keep draining the buffer to prevent hardware crashes
        elif self.state == AudioState.WAITING_FOR_STT or self.state == AudioState.WAITING_FOR_SYSTEM:
            pass

    def send_to_stt(self):
        """
        Sends the recorded audio frames to the STT server for transcription. It first checks if the STT service is available,
        and if so, it combines the recorded audio frames into a single array, converts it to a list, and sends it in a service request.
        It uses an asynchronous call and sets up a callback to handle the response when it arrives.
        """

        if not self.stt_client.wait_for_service(timeout_sec=1.0):
            self.get_logger().error("STT Service offline! Dropping audio.")
            self.reset_to_idle()
            return

        # Combine arrays and convert to standard Python list for ROS 2 network serialization
        full_audio_array = np.concatenate(self.speech_frames)
        audio_list = full_audio_array.tolist()

        req = Transcribe.Request()
        req.audio_data = audio_list
        
        future = self.stt_client.call_async(req)
        future.add_done_callback(self.stt_callback)

    def maybe_play_conversation_sound(self):
        """
        Plays a random conversation sound with a fixed probability after speech capture ends.
        It is skipped for the first utterance immediately after wake word detection.
        """
        if self.is_first_utterance_after_wake or not self.conversation_sound_files or random.random() >= CONVERSATION_SOUND_CHANCE:
            return

        sound_to_play = random.choice(self.conversation_sound_files)
        try:
            subprocess.run(
                ['aplay', '-q', sound_to_play],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL
            )
        except Exception as e:
            self.get_logger().warn(f"Failed to play conversation sound: {e}")

    def stt_callback(self, future):
        """
        Callback function that is called when the STT service responds. It checks if the response indicates success,
        and logs a warning if the STT server reported a failure. If there was an exception during the service call,
        it logs an error with the exception details. Finally, it transitions the node to the WAITING_FOR_TTS state
        to be ready for the next interaction.
        """
        try:
            response = future.result()
            if not response.success:
                self.get_logger().warn("STT server reported a failure.")
                self.reset_to_idle()
                return
        except Exception as e:
            self.get_logger().error(f"STT Service call failed: {e}")
            self.reset_to_idle()
            return
        
        # Success: Now wait for the robot to actually speak or execute the tool call and finish.
        self.state = AudioState.WAITING_FOR_SYSTEM
        self.get_logger().info("STT complete. Waiting for robot to finish speaking or executing tool call...")

    def ready_callback(self, msg):
        """
        Called when the conversation manager node signals that it is ready for follow-up.
        """
        if self.state == AudioState.WAITING_FOR_SYSTEM and msg.data == True:
            self.state = AudioState.WAITING_FOR_FOLLOW_UP
            self.follow_up_duration_sec = 0.0
            self.ring_buffer.clear()
            self.speech_frames.clear()
            self.get_logger().info("System ready. Listening for follow-up (10s timeout)...")

    def end_callback(self, msg):
        """
        Called when the Manager node explicitly terminates the conversation workflow.
        """
        if msg.data == True:
            self.get_logger().info("Conversation terminated by system. Returning to wake word.")
            self.reset_to_idle()

    def reset_to_idle(self):
        """
        Resets the node back to the WAITING_FOR_WAKE state, clearing the ring buffer and speech frames to be ready for the next interaction.
        """
        self.ring_buffer.clear()
        self.speech_frames.clear()
        self.is_first_utterance_after_wake = False
        self.state = AudioState.WAITING_FOR_WAKE
        self.get_logger().info("Ready for next interaction.")

    def destroy_node(self):
        """
        Cleans up the audio stream and PyAudio instance when the node is destroyed to ensure proper resource management.
        """
        self.stream.stop_stream()
        self.stream.close()
        self.p.terminate()
        super().destroy_node()

def main(args=None):
    rclpy.init(args=args)
    node = AudioCaptureNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()