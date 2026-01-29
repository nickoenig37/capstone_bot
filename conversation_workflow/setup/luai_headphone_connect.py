import subprocess

def force_bluetooth_profile(mac_address):
    # Convert MAC to PulseAudio card name format: 80:99:E7 -> 80_99_E7
    card_name = f"bluez_card.{mac_address}"
    
    print(f"Forcing audio profile for {card_name}...")
    
    try:
        # 1. Force the profile to Handsfree
        subprocess.run(
            ["pactl", "set-card-profile", card_name, "handsfree_head_unit"],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        
        # 2. Set it as the default source
        source_name = f"bluez_source.{mac_address.replace(':', '_')}.handsfree_head_unit"
        subprocess.run(
            ["pactl", "set-default-source", source_name],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        
        print("Microphone profile set successfully.")
        
    except subprocess.CalledProcessError:
        print("Failed to set audio profile. Is the headset connected?")

force_bluetooth_profile("80_99_E7_9A_37_3D")