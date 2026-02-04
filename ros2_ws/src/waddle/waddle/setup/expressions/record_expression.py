# Add parent directory to path
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

import json
from robot_components.duck_config import DuckConfig
from robot_components.rustypot_position_hwi import HWI

def record_emote(output_filename="new_emote.json"):
    # 1. Setup HWI
    duck_config = DuckConfig("../../config/duck_config/duck_config.json")
    hwi = HWI(duck_config)
    
    # Initialize connection but DO NOT use standard turn_on() 
    # because that sets high KPs (stiff motors).
    # We want "limp" mode to move it by hand.
    
    print("DISABLING TORQUE. Hold the robot!")
    hwi.io.disable_torque(list(hwi.joints.values()))
    
    keyframes = []
    
    print(f"\n--- RECORDING MODE: {output_filename} ---")
    print("Move the robot to a pose.")
    print("Press [ENTER] to save a keyframe.")
    print("Type 'q' and [ENTER] to finish and save.")
    
    while True:
        user_input = input("Save Keyframe? (Enter/q): ")
        
        if user_input.lower() == 'q':
            break
            
        # Get current positions from servos
        # Note: We need the raw angles, not the offset-adjusted ones ideally, 
        # but your HWI handles offsets in get_present_positions.
        # We will save exactly what get_present_positions returns.
        
        # We ignore antennas if they aren't critical for the pose
        current_pos_array = hwi.get_present_positions(ignore=[])
        
        if current_pos_array is None:
            print("Error reading motors! Check connection.")
            continue
            
        # Convert numpy array back to dictionary mapping for readability/safety
        # We need to map the values back to the keys in hwi.joints order
        # Your get_present_positions returns a list based on self.joints keys order.
        
        frame_data = {}
        joint_names = list(hwi.joints.keys())
        
        for i, angle in enumerate(current_pos_array):
            if i < len(joint_names):
                frame_data[joint_names[i]] = float(angle)
        
        # Ask for a duration for this move (how long to get to this pose)
        try:
            duration = float(input("Duration to reach this pose (sec) [default 1.0]: ") or 1.0)
        except ValueError:
            duration = 1.0
            
        keyframe = {
            "duration": duration,
            "joints": frame_data
        }
        
        keyframes.append(keyframe)
        print(f"Recorded Frame {len(keyframes)}")

    # Save to file
    with open(output_filename, 'w') as f:
        json.dump(keyframes, f, indent=4)
    
    print(f"Saved {len(keyframes)} frames to {output_filename}")
    hwi.turn_off()

if __name__ == "__main__":
    record_emote()