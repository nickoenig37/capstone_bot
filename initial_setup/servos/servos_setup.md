# Servo Setup

Use this guide when connecting the servo controller board for the first time.

## Give The User Serial Access

Add your user to the `dialout` group:

```bash
sudo usermod -aG dialout $USER
```

Reboot, then confirm the group was applied:

```bash
groups
```

## Identify The Servo Controller

Before plugging in the controller, start watching kernel logs:

```bash
dmesg -w
```

After you connect the controller, note the new serial device that appears. In many setups it is `ttyACM0`, but use the device name reported on your machine.

## Next Step

Pass the detected serial device into `set_servo_positions.py` when you are ready to test or configure the motors.

Verify the controller path with a motor test before moving on to runtime calibration.
