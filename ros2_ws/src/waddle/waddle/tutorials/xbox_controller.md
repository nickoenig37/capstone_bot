# Setup xbox one controller over bluetooth
- Tutorial For: xbox_controller.py and testing the connection of the controller and buttons pressed
- NOTE: This tutorial needs to be followed for every new controller!
- Before running anything, run the following command and make sure `input` is in the list of permissions:

```
groups
```

- If `input` is not in the list of permissions, run the following command and reboot the nano, and run `groups` again to check that the permission has been added:

```
sudo usermod -a -G input $USER
sudo reboot
```

- Run the following commands to discover the controller:

```bash
bluetoothctl
scan on
```

- Turn your xbox one controller on and set it in pairing mode by long pressing the sync button on the top of the controller.
  - When powered on, it should be blinking slowly, and it should be blinking quickly if it is in sync mode.
- Wait for the controller to appear in the list. The output should look something like:

```bash
[NEW] Device F4:6A:D7:B6:A4:6F Xbox Wireless Controller
```

- The mac address is the hash of random letters and colon's. Run the following commands with the mac address in the same bluetooth terminal:
  - The mac address should be permanent for controllers, never changing!

```bash
pair <controller_mac_address>
trust <controller_mac_address>
connect <controller_mac_address>
```

- The led on the controller should stop blinking and stay on. You can test that it's working by running the following command:
  - It should have a lot of weird symbols, and when you click a controller button, more weird symbols should appear.
  - If this file does not exist, or no symbols are appearing upon button clicks, the controller is not correctly connected.

```bash
cat /dev/input/js0
```

- Last but not least, run the following script to test the controllers connection with pygame and its application to the robot's movement:
  - If you see a large array that changes with every button click, the controller is successfully connected!

```bash
python robot_setup/controller/xbox_controller.py
```

- If you get the following error, that means that the controller is not connected and could not be found:

```python
python xbox_controller.py 
pygame 2.6.1 (SDL 2.28.4, Python 3.10.12)
Hello from the pygame community. https://www.pygame.org/contribute.html
Traceback (most recent call last):
  File "/home/waddle/capstone_bot/robot_setup/controller/xbox_controller.py", line 215, in <module>
    controller = XBoxController(20)
  File "/home/waddle/capstone_bot/robot_setup/controller/xbox_controller.py", line 29, in __init__
    self.p1 = pygame.joystick.Joystick(0)
pygame.error: Invalid joystick device number
```

- NOTE: Once the controller has been bluetooth connected once to the nano, it should consistently connect back to it everytime the controller is turned on while the nano is on. If it does not do this, then simply follow the same instructions above to re-connect it.