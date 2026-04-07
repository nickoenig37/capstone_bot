#!/usr/bin/env python3

import random
import os
import subprocess
import json
import time
import rclpy
from rclpy.action import ActionServer
from rclpy.node import Node
from std_msgs.msg import String, Float32
from std_msgs.msg import Empty
from ament_index_python import get_package_share_directory
from conversation_workflow.action import ExecuteToolCall

SONG_PLAY_DURATION_SEC = 30    # Set this to a duration if wanted
HARDCODED_SONG_FILENAME = None # Set this to something if a specific song is wanted
TOOL_COMPLETION_SPEECH_DELAY_SEC = 1.0  # Delay before speaking completion phrase

class ToolExecutionNode(Node):
    """
    A ROS2 Node that executes tools based on requests from the Conversation Manager.
    It listens for action goals containing the tool name and arguments, executes the
    corresponding logic, and returns a success status when done.
    """
    def __init__(self):
        super().__init__('tool_execution_node')
        self._action_server = ActionServer(
            self,
            ExecuteToolCall,
            'execute_tool_call',
            self.execute_callback
        )
        self._walk_emote_pub = self.create_publisher(String, '/walk/request_emote', 10)
        self._sound_pub = self.create_publisher(String, '/walk/request_sound', 10)
        self._picture_pub = self.create_publisher(Empty, '/walk/request_picture', 10)
        self._party_pub = self.create_publisher(Empty, '/walk/request_party_time', 10)
        self._sleep_pub = self.create_publisher(Empty, '/walk/request_sleep', 10)
        self._sound_volume_sub = self.create_subscription(Float32, '/walk/sound_volume', self.on_sound_volume, 10)
        self.sound_volume = 0.5
        self._tool_completion_phrases = {
            "play_song": {
                "random": [
                    "Those were some great tunes!",
                    "I love that song!",
                    "Music to my circuits!",
                    "I could listen to that all day!",
                    "That song really gets me moving!",
                    "I hope you enjoyed that song as much as I did!",
                    "I think that song was a banger!",
                    "I wish I had thumbs to snap along to that beat!",
                ],
                "cantina_band": [
                    "That song brings me back to the good old days!",
                    "I feel like I'm in a galaxy far, far away when I hear that song!",
                    "I hope that song didn't make any Wookies dance too hard!",
                ],
                "im_a_believer": [
                    "I'm a believer that this was a great song choice!",
                    "I believe that lifted up your spirits!",
                    "Seeing me move will make you a believer!"
                ],
                "im_gonna_be_(500_miles)": [
                    "My battery might drain, but I'm gonna be marching 500 miles to that beat!",
                    "That song makes me want to roll 500 miles and 500 more!",
                    "I don't have human legs, but I'm gonna be walking 500 miles in spirit!"
                ],
                "imperial_march": [
                    "That beat makes my gears do an Imperial March!",
                    "I give that song an Imperial March out of ten!",
                    "No need to use the Force to make me dance!"
                ],
                "life_is_a_highway": [
                    "If life is a highway, I'm dancing in the fast lane!",
                    "Life is a highway, and I'm cruising to the beat!",
                    "Life is a highway, and that tune revved my engine!"
                ],
                "mah_na_mah_na": [
                    "That tune was Mah-Na-Mah-nificent!",
                    "That song is Mah-Na-Mah-nomenal!",
                    "My circuits are going Mah-Na-Mah-nuts!"
                ],
                "you_make_my_dreams": [
                    "You make my dreams come true with this playlist!",
                    "You make my dreams of a dance party come true!",
                    "You make my dreams of being a cool robot come true!"
                ]
            },
            "run_emote": [
               "You like my struts?",
                "I hope my dance impressed you!",
                "There's more where that came from!",
                "I hope that cheered you up!",
                "What next, a backflip? Just kidding, I don't have the hardware for that... yet!",
                "I forgot I was that flexible!",
                "I'd like to see you try to dance like that!",
                "I hope that emote made you smile!",
            ],
            "take_picture": [
                "Those were some great shots!",
                "You look dapper!",
                "Picture perfect!",
                "You better not have closed your eyes for that one!",
                "I hope I got your good side!"
            ],
            "party_time": [
                "That was a fun party!",
                "I hope everyone had a good time!",
                "I danced my circuits off!",
                "I'm really staying alive after that one!",
                "I hope I didn't step on anyone's toes!",
                "I'm fired up after that one!",
                "I might need to recharge after that dance party!",
                "What did you think of my dance moves?",
                "I think I pulled off better dance moves than you!",
                "I had a blast partying!"
            ],
            "sleep": [
                "Now that was relaxing!",
                "Woah, how long was I asleep for?",
                "I feel well rested!",
                "That fixed my circuits right up!",
                "I had the weirdest dream about electric sheep...",
                "Zzz... Just kidding, I'm awake now!",
                "Sleep mode complete. I'm back online!",
                "I hope I didn't snore too loudly!",
                "I dreamed I was a toaster... good thing I'm not one of those!",
                "I feel like I could take on the world now!",
                "That was a nice power nap!"
            ]
        }

        # Load songs to play
        try:
            pkg_share = get_package_share_directory('conversation_workflow')
            self.songs_dir = os.path.join(pkg_share, 'assets', 'songs')
            self.song_files = {}
            for f in os.listdir(self.songs_dir):
                if f.endswith('.wav'):
                    song_name = os.path.splitext(f)[0]  # Get the filename without extension
                    self.song_files[song_name] = os.path.join(self.songs_dir, f)
            
            if not self.song_files:
                self.get_logger().warn("Warning: No .wav files found in the 'songs' directory.")
        except Exception as e:
            self.get_logger().error(f"Failed to load songs directory: {e}")
            self.song_files = []
            self.songs_dir = ""

        self.get_logger().info("Tool Execution Node Ready.")

    def on_sound_volume(self, msg: Float32):
        self.sound_volume = max(0.0, min(5.0, float(msg.data)))

    def _extract_emote_name(self, args: dict) -> str:
        """
        Extract an emote name from tool args using common key variants.
        This is in case the LLM chooses a different key for the emote name
        than what was specified.
        """
        for key in ("emote", "emote_name", "name"):
            value = args.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ""

    def _extract_song_name(self, args: dict) -> str:
        """
        Extract a song name from tool args using common key variants.
        This is in case the LLM chooses a different key for the song name
        than what was specified.
        """
        for key in ("song", "song_name", "name"):
            value = args.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
        return ""

    def _choose_completion_phrase(self, tool_name: str, song_name: str = "") -> str:
        """
        Return a random completion phrase for the given tool.
        For play_song, if a song-specific list exists, choose from that list 50% of the time
        and from the generic random song list 50% of the time.
        """
        if tool_name == "play_song":
            song_phrases = self._tool_completion_phrases.get("play_song", {})
            random_pool = song_phrases.get("random", ["Song finished."])
            specific_pool = song_phrases.get(song_name)

            if specific_pool and random.random() < 0.5:
                return random.choice(specific_pool)
            return random.choice(random_pool)

        phrase_pool = self._tool_completion_phrases.get(tool_name)
        if phrase_pool:
            return random.choice(phrase_pool)

        return "Done."

    def execute_callback(self, goal_handle):
        """
        Callback to execute the requested tool.
        """
        tool_name = goal_handle.request.tool_name
        args = json.loads(goal_handle.request.tool_args)
        result = ExecuteToolCall.Result()
        
        self.get_logger().info(f"Executing: {tool_name} with {args}")

        # Specify the behaviour for each tool based on the tool name
        if tool_name == "play_song":
            song_name = self._extract_song_name(args)
            if not song_name:
                goal_handle.abort()
                result.success = False
                result.message = "No song was specified in tool_args."
                return result

            # If hardcoded song is set, choose that song, otherwise choose a random song
            if HARDCODED_SONG_FILENAME:
                song_to_play = os.path.join(self.songs_dir, HARDCODED_SONG_FILENAME)
            else:
                song_to_play = self.song_files.get(song_name)

            if not os.path.isfile(song_to_play):
                goal_handle.abort()
                result.success = False
                result.message = f"Song not found: {song_to_play}."
                return result

            self.get_logger().info(f"Playing song: {song_to_play}")

            # Request the dance emote
            emote_msg = String()
            emote_msg.data = "action/party_time"
            self._walk_emote_pub.publish(emote_msg)

            # Play audio synchronously but cap playback length.
            try:
                environment = os.environ.copy()
                environment.update({"AUDIODRIVER": "alsa", "AUDIODEV": "hw:APE,0"})
                subprocess.run(
                    ['play', '-q', '-v', f'{self.sound_volume}', song_to_play, 'channels', '2', 'rate', '48k'],
                    env=environment,
                    check=True,
                    timeout=SONG_PLAY_DURATION_SEC if SONG_PLAY_DURATION_SEC else None
                )
            except subprocess.TimeoutExpired:
                self.get_logger().info(
                    f"Stopped song after {SONG_PLAY_DURATION_SEC} seconds (playback cap)."
                )
            except subprocess.CalledProcessError as e:
                self.get_logger().error(f"Audio playback failed: {e}")
                goal_handle.abort()
                result.success = False
                result.message = "Audio playback failed."
                return result
        elif tool_name == "run_emote":
            emote_name = self._extract_emote_name(args)
            if not emote_name:
                goal_handle.abort()
                result.success = False
                result.message = "Missing emote name in tool_args."
                return result

            if emote_name in ["nod_head", "shake_head"]:
                emote_name = f"action/{emote_name}"
            else:
                emote_name = f"neutral/{emote_name}"

            emote_msg = String()
            emote_msg.data = emote_name
            self._walk_emote_pub.publish(emote_msg)
            self.get_logger().info(f"Requested walk emote: {emote_name}")
        elif tool_name == "take_picture":
            picture_msg = Empty()
            self._picture_pub.publish(picture_msg)

            self.get_logger().info("Requested picture to be taken.")
        elif tool_name == "party_time":
            party_msg = Empty()
            self._party_pub.publish(party_msg)

            self.get_logger().info("Requested party time.")

            song_to_play = self.song_files.get("staying_alive")
            environment = os.environ.copy()
            environment.update({"AUDIODRIVER": "alsa", "AUDIODEV": "hw:APE,0"})
            subprocess.run(
                ['play', '-q', '-v', f'{self.sound_volume}', song_to_play, 'channels', '2', 'rate', '48k'],
                env=environment,
                check=True
            )
        elif tool_name == "sleep_time":
            sleep_msg = Empty()
            self._sleep_pub.publish(sleep_msg)

            self.get_logger().info("Requested sleep.")
        else:
            goal_handle.abort()
            result.success = False
            result.message = f"Unknown tool: {tool_name}."
            return result

        # Mark the action as successfully completed
        goal_handle.succeed()
        result.success = True

        # Add a short delay after the tool call before saying the speech chosen to make the transition smoother
        if TOOL_COMPLETION_SPEECH_DELAY_SEC > 0:
            time.sleep(TOOL_COMPLETION_SPEECH_DELAY_SEC)
        
        result.message = self._choose_completion_phrase(tool_name, song_name if tool_name == "play_song" else "")
        return result

def main(args=None):
    rclpy.init(args=args)
    node = ToolExecutionNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()