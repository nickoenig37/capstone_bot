# IMU Setup

This tutorial covers the IMU wiring and the steps needed to run `raw_imu.py`.

## Wiring

| IMU Pin | Description | Board Connection | Wire Color |
| --- | --- | --- | --- |
| VCC-1 | Power supply | 3.3V or 5V | Red |
| GND-9 | Ground | GND | Black |
| SDA-3 | I2C data | SDA | Blue |
| SCL-5 | I2C clock | SCL | Yellow |

## Permissions

Add your user to the `i2c` group:

```bash
sudo usermod -aG i2c $USER
```

Reboot, then check that `i2c` appears in the group list:

```bash
groups
```

## Required Tools

Install I2C tools and Python packaging support:

```bash
sudo apt-get update
sudo apt-get install -y i2c-tools python3-pip
```

## Confirm The Bus

Scan the available I2C buses and look for the IMU address in the output:

```bash
sudo i2cdetect -y -r 1
sudo i2cdetect -y -r 7
```

## Python Dependencies

Install the drivers used by the IMU scripts:

```bash
pip3 install adafruit-blinka
pip3 install adafruit-circuitpython-bno08x
```

## Sanity Check

Before running the main IMU script, confirm that Blinka can see the board and initialize I2C:

```python
import board
import busio

print(f"Board detected: {board.board_id}")
try:
    i2c = busio.I2C(board.SCL, board.SDA)
    print("I2C Bus Initialized successfully.")
    print("Scan results:", [hex(i) for i in i2c.scan()])
    i2c.deinit()
except Exception as e:
    print(f"I2C Init Failed: {e}")
    print("Troubleshooting: check permissions or verify the wiring.")
```

## Run The IMU Script

Once the wiring and permissions are correct, run the IMU reader from the runtime or ROS package that uses it.
