# Jetson Pin Configuration

Use this guide when you need to create or update a Jetson pinmux overlay for the capstone robot.

## Workflow

1. Edit `waddle_pin_configuration.dts` or create a new `.dts` file with the desired pin settings.
1. Compile the device tree overlay:

```bash
dtc -O dtb -o waddle_pin_configuration.dtbo waddle_pin_configuration.dts
```

1. Copy the generated overlay into `/boot`:

```bash
sudo cp waddle_pin_configuration.dtbo /boot
```

1. Open Jetson-IO and load the new overlay:

```bash
sudo /opt/nvidia/jetson-io/jetson-io.py
```

1. In the UI, choose `Configure Jetson 40pin Header`, then `Configure for compatible hardware`, then select the overlay name from the `.dts` file.
1. Save the pin changes and reboot the Jetson.

## Validation

After reboot, confirm the pins behave as expected before moving on to the servo, microphone, or IMU setup steps.

## Notes

- Keep a working copy of the previous overlay while iterating.
- If Jetson-IO reports an error, fix the `.dts` file and repeat the compile and copy steps.
