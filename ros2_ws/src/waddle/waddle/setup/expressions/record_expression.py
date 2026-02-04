# Add parent directory to path
import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '../..')))

import argparse
import json
from robot_components.duck_config import DuckConfig
from robot_components.rustypot_position_hwi import HWI

def record_emote(expressions_dir, expressions_filename):
    """
    Records an expression by allowing the user to manually move the robot to desired poses.
    Each pose is saved as a keyframe with a specified duration to reach that pose.
    The final expression is saved as a JSON file in the specified expressions directory.
    """

    # Check if output directory exists, otherwise throw error
    if not os.path.exists(expressions_dir):
        raise FileNotFoundError(f"Expressions directory does not exist: {expressions_dir}")

    # Setup HWI, the interface to the servos
    duck_config = DuckConfig("../../config/duck_config/duck_config.json")
    hwi = HWI(duck_config)

    # Move robot to starting position which is what position the robot would initiate the expression in
    print("Moving robot to starting position.")
    hwi.turn_on()
    
    # Initialize connection and disable the torque to be able to move the robot to the desired expression position
    print("DISABLING TORQUE. Hold the robot!")
    hwi.io.disable_torque(list(hwi.joints.values()))
    
    # Holds a list of each position of the expression
    keyframes = []
    
    print(f"\n--- RECORDING MODE: {expressions_filename} ---")
    print("Move the robot to a pose.")
    print("Press [ENTER] to save a keyframe.")
    print("Type 'q' and [ENTER] to finish and save.")
    
    while True:
        user_input = input("Save Keyframe? (Enter/q): ")
        
        if user_input.lower() == 'q':
            break
            
        # Get currenet position from servos
        current_pos_array = hwi.get_present_positions(ignore=[])
        if current_pos_array is None:
            print("Error reading motors! Check connection.")
            continue
            
        # Convert numpy array back to dictionary mapping for readability/safety        
        frame_data = {}
        joint_names = list(hwi.joints.keys())
        for i, angle in enumerate(current_pos_array):
            if i < len(joint_names):
                frame_data[joint_names[i]] = float(angle)
        
        # Ask for a duration for this movement (how long to get to this pose)
        try:
            duration = float(input("Duration to reach this pose (sec) [default 1.0]: ") or 1.0)
        except ValueError:
            duration = 1.0
        
        keyframes.append({
            "duration": duration,
            "joints": frame_data
        })
        print(f"Recorded Frame {len(keyframes)}")

    # Save to file
    output_filename = os.path.join(expressions_dir, expressions_filename + ".json")
    with open(output_filename, 'w') as f:
        json.dump(keyframes, f, indent=4)
    
    print(f"Saved {len(keyframes)} frames to {output_filename}")
    hwi.turn_off()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--expression_dir",
        type=str,
        required=False,
        default="../../config/expressions/",
    )
    parser.add_argument("--expression_name", type=str, required=True)
    args = parser.parse_args()

    record_emote(args.expression_dir, args.expression_name)