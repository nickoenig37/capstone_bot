# Setup xbox one controller over bluetooth
- Turn your xbox one controller on and set it in pairing mode by long pressing the sync button on the top of the controller.
- Run the following commands to discover the controller:

```bash
bluetoothctl
scan on
```

- Wait for the controller to appear in the list, then run:

```bash
pair <controller_mac_address>
trust <controller_mac_address>
connect <controller_mac_address>
```

- The led on the controller should stop blinking and stay on. You can test that it's working by running:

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