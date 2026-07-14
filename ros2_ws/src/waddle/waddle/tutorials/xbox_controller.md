# Xbox Controller Setup

Use this tutorial for `xbox_controller.py` and for validating controller input over Bluetooth. Repeat the pairing steps for each new controller.

## Permissions

Check that the `input` group is present:

```bash
groups
```

If `input` is missing, add the user and reboot:

```bash
sudo usermod -a -G input $USER
sudo reboot
```

## Pair The Controller

Open Bluetooth discovery mode:

```bash
bluetoothctl
scan on
```

Put the controller into pairing mode by holding the sync button until the LED starts blinking quickly. When it appears in the scan results, pair it with the reported MAC address:

```bash
pair <controller_mac_address>
trust <controller_mac_address>
connect <controller_mac_address>
```

## Validate Input

After pairing, the LED should stay on. You can check low-level input with:

```bash
cat /dev/input/js0
```

If the controller is connected, the output will change when buttons are pressed or sticks are moved.

## Run The Python Test

Use the controller test script from this repository:

```bash
python3 Open_Duck_Mini_Runtime/mini_bdx_runtime/mini_bdx_runtime/xbox_controller.py
```

If the script cannot find a joystick device, the controller is not connected correctly.

## Notes

- Once paired successfully, the controller should reconnect automatically while the robot is powered on.
- If it stops reconnecting, repeat the pairing flow from the start.
