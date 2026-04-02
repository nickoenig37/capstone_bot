# Add parent directory to path
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

import argparse
import time
import json
import math
from robot_components.duck_config import DuckConfig
from robot_components.rustypot_position_hwi import HWI

class EmotePlayer:
    def __init__(self, duck_config, hwi):
        self.duck_config = duck_config
        self.hwi = hwi
        self.control_freq = 50 # Hz
        
    def load_emote(self, filename):
        if not os.path.exists(filename):
            raise FileNotFoundError(f"Emote file does not exist: {filename}")

        with open(filename, 'r') as f:
            return json.load(f)

    def interpolate_pose(self, start_pose, end_pose, t):
        """
        Smooth interpolation between two dictionaries of joint angles.
        t is between 0.0 (start) and 1.0 (end).
        """
        eased_t = 0.5 * (1.0 - math.cos(math.pi * max(0.0, min(1.0, t))))
        current_cmd = {}
        all_joints = set(start_pose.keys()) | set(end_pose.keys())
        for joint in all_joints:
            if joint in start_pose and joint in end_pose:
                s = start_pose[joint]
                e = end_pose[joint]
            elif joint in end_pose:
                # New joint introduced in this keyframe: hold target value.
                s = end_pose[joint]
                e = end_pose[joint]
            else:
                # Joint omitted in this keyframe: hold previous value.
                s = start_pose[joint]
                e = start_pose[joint]
            current_cmd[joint] = s + (e - s) * eased_t
        return current_cmd

    def play(self, filename):
        keyframes = self.load_emote(filename)
        
        # Get initial state
        # We need to map the array back to a dict to match our JSON structure
        current_vals = self.hwi.get_present_positions()
        joint_names = list(self.hwi.joints.keys())
        start_pose = {name: val for name, val in zip(joint_names, current_vals)}

        print(f"Playing {filename}...")
        
        for frame in keyframes:
            # Treat omitted joints as "hold previous value" so sparse keyframes
            # don't drop state and later-introduced joints are tracked correctly.
            target_pose = dict(start_pose)
            target_pose.update(frame['joints'])
            duration = frame['duration']
            
            steps = int(duration * self.control_freq)
            dt = 1.0 / self.control_freq
            
            # Execute interpolation loop
            for step in range(steps):
                loop_start = time.time()
                
                # t goes from 0 to 1
                t = (step + 1) / steps 
                
                # Calculate interpolated positions
                cmd_pose = self.interpolate_pose(start_pose, target_pose, t)
                
                # Send to robot
                self.hwi.set_position_all(cmd_pose)
                
                # Maintain frequency
                elapsed = time.time() - loop_start
                time.sleep(max(0, dt - elapsed))
            
            # Update start_pose for the next segment
            start_pose = dict(target_pose)
            
        print("Emote finished.")

if __name__ == "__main__":
    # Ex run. py --expression_file ../../config/expressions/shake_head.json
    parser = argparse.ArgumentParser()
    parser.add_argument("--expression_file", type=str, required=True)
    parser.add_argument("--no_turn_on", action="store_true", help="Skip turning the robot on before playing the expression")
    args = parser.parse_args()

    # Initialize HWI to pass into EmotePlayer
    duck_config = DuckConfig("../../config/duck_config/duck_config.json")
    hwi = HWI(duck_config)

    # Set robot to starting position before playing emote unless skipped.
    if not args.no_turn_on:
        print("Moving robot to starting position.")
        hwi.turn_on()

    player = EmotePlayer(duck_config, hwi)
    player.play(args.expression_file)