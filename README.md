# Waddle
This is the repo for the capstone project: Waddle, by team QUACK.

## Common Commands Needed

### To create a venv
- python -m venv venv

### To activate the venv
- source venv/bin/activate

### Accessing GPIO pin configuration
- sudo /opt/nvidia/jetson-io/jetson-io.py

## Important Nano Setup Tips

## Tips and Important things to Know for setting up Orin Nano

### Setting up SDK:
This video does a very good job of explaining how to set up the SDK for Orin Nano:
https://www.youtube.com/watch?v=q4fGac-nrTI&t=223s

### VERY IMPORTANT NOTE: 
**Make sure that you manually put the device into recovery mode, which is shown in the video, but the ordering of the steps may screw with you a bit.**
- So, with the nano powered off you use a jumper cap to temporarily connect pins 9 and 10 on the button header (J14) while powering the board on. This places the device in Force Recovery Mode, and you can then connect it to a host PC via a USB-C cable