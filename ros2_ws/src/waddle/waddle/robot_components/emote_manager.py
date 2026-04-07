import json
import os
import math

class EmoteManager:
    def __init__(self):
        self.playing = False
        self.keyframes = []
        self.current_frame_idx = 0
        self.frame_time = 0.0
        self.start_pose = {}
        self.target_pose = {}

    def play(self, filename, current_positions):
        if not os.path.exists(filename):
            print(f"Emote file missing: {filename}")
            return

        with open(filename, 'r') as f:
            self.keyframes = json.load(f)

        if not self.keyframes:
            return

        self.playing = True
        self.current_frame_idx = 0
        self.frame_time = 0.0
        # Capture the robot's state at the exact moment the emote starts
        self.start_pose = current_positions.copy()
        # Build a cumulative target pose so joints omitted in later frames keep
        # their last commanded value instead of dropping out.
        self.target_pose = self.start_pose.copy()
        self.target_pose.update(self.keyframes[0]['joints'])
        print(f"Started playing emote: {filename}")

    def step(self, dt, current_positions):
        if not self.playing:
            return {}

        frame = self.keyframes[self.current_frame_idx]
        duration = max(0.001, frame['duration']) # Prevent division by zero
        
        self.frame_time += dt
        t = min(1.0, self.frame_time / duration)
        eased_t = 0.5 * (1.0 - math.cos(math.pi * t))

        cmd_pose = {}
        # Interpolate only the joints specified in the emote file
        for joint, target_val in self.target_pose.items():
            start_val = self.start_pose.get(joint, current_positions.get(joint, target_val))
            cmd_pose[joint] = start_val + (target_val - start_val) * eased_t

        # If the current keyframe is finished, move to the next
        if t >= 1.0:
            self.current_frame_idx += 1
            self.frame_time = 0.0
            self.start_pose = self.target_pose.copy()

            if self.current_frame_idx >= len(self.keyframes):
                self.playing = False
                print("Emote finished.")
            else:
                self.target_pose = self.start_pose.copy()
                self.target_pose.update(self.keyframes[self.current_frame_idx]['joints'])

        return cmd_pose