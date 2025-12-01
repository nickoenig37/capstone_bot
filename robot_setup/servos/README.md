## Instructions To Setup Servos
- Have to run the following command to make sure user has access to dialout:

`sudo usermod -aG dialout $USER`

- After rebooting and running `groups`, `dialout` should be in the list!
- Before connecting the servo controller, run the following:

`dmesg -w`

- Once you connect the servo controller, you will see a new device connected that will tell you where it connected, which needs to be provided to `configure_all_servos.py`
  - It should be `ttyACM0`, unless we change where the servo controller is connected

