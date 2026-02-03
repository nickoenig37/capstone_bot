import rclpy
from rclpy.node import Node
from std_msgs.msg import Bool
import pyaudio
import numpy as np
import os
from ament_index_python.packages import get_package_share_directory

from conversation_workflow.components.wake_word.wake_word import WakeWord

CHUNK_SIZE = 1280                     # Number of audio samples per frame
MODEL_PATH = "waddle_wake_word.onnx"  # Default model filename

class WakeWordNode(Node):
    """
    A ROS2 Node that uses the WakeWord component to listen for a wake word via microphone input.
    This publishes a Boolean message to the /waddle/wake_detected topic when the wake word is detected.
    """
    def __init__(self):
        super().__init__('wake_word_node')

        # Set parameters to be able to be changed live via ROS params
        self.declare_parameter('threshold', 0.25)

        # Finds the 'models' folder
        pkg_share = get_package_share_directory('conversation_workflow')
        model_path = os.path.join(pkg_share, 'components', 'wake_word', MODEL_PATH)

        self.get_logger().info(f"--- Initializing Wake Word Node with: {model_path} ---")

        # Initialize the wake word engine
        self.engine = WakeWord(model_path=model_path)

        # Setup audio to be constantly reading from mic
        self.p = pyaudio.PyAudio()
        self.stream = self.p.open(
            format=pyaudio.paInt16,
            channels=1,
            rate=16000,
            input=True,
            frames_per_buffer=CHUNK_SIZE
        )

        # Setup publisher to notify when wake word is detected. Publishes a bool to /waddle/wake_detected, with a max queue size of 10
        # Publishes True when wake word is detected
        self.publisher_ = self.create_publisher(Bool, '/waddle/wake_detected', 10)

        # Initialize a main loop that checks the mic 100 times a second (0.01s), running faster than the audio rate (0.08s) to keep the buffer empty
        # A timer loop must be used, since a while loop would block ROS from working
        self.create_timer(0.01, self.audio_callback)

        self.get_logger().info("Wake Word Node is LISTENING...")

    def audio_callback(self):
        """
        The main loop that reads audio data, processes it, and checks for wake word detection.
        """

        # 1. A non-blocking check that returns early if there is no audio data in the stream
        if self.stream.get_read_available() < CHUNK_SIZE:
            return 

        # 2. Read raw audio data from the microphone stream, and convert to a int16 numpy array
        data = self.stream.read(CHUNK_SIZE, exception_on_overflow=False)
        audio_int16 = np.frombuffer(data, dtype=np.int16)

        # 3. Process whether the wake word is present in the audio data, using the wake word engine
        score = self.engine.process_audio_data(audio_int16)

        # Log the current score for visibility, overwriting the previous line to not pollute the console
        print(f"\rCurrent Score: {score:.4f}", end='', flush=True)

        # 4. If the score exceeds the threshold that we say a wake word has been detected, publish a wake detected message and reset the engine
        threshold = self.get_parameter('threshold').value
        if score > threshold:
            # Empty print to create a new line after the current score line
            print("")
            self.get_logger().info(f"WAKE DETECTED (Score: {score:.2f})\n")
            
            # Publish TRUE to the /waddle/wake_detected topic
            msg = Bool()
            msg.data = True
            self.publisher_.publish(msg)

            # Reset the engine to avoid double-triggering on the same audio
            self.engine.reset()

    def destroy_node(self):
        self.get_logger().info("Stopping Audio Stream...")
        self.stream.stop_stream()
        self.stream.close()
        self.p.terminate()
        super().destroy_node()

def main(args=None):
    rclpy.init(args=args)
    node = WakeWordNode()
    
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as e:
        print(f"Error: {e}")
    finally:
        node.destroy_node()
        rclpy.shutdown()