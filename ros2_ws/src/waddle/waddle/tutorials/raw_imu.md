# IMU Setup Guide and Important Information on IMU
- Tutorial For: raw_imu.py, and testing the IMU connection and its values read

### Pin mapping
| IMU Pin | Description      | Connection on Board | Wire Color        |
|---------|------------------|---------------------|-------------------|
| VCC- 1    | Power Supply     | 3.3V or 5V         |   Red                |
| GND- 9     | Ground           | GND                 |   Black              |
| SDA- 3     | I2C Data Line    | SDA                 |      Blue          |
| SCL- 5     | I2C Clock Line   | SCL                 |   Yellow              |

If not already done, add your user to the i2c group to have permission to access the i2c bus:

```bash
sudo usermod -aG i2c $USER
```
- Need to restart after this
- Check by making sure i2c is listed in groups:
```bash
groups
```

Install this (if not already installed) to access GPIO pin configuration:
```bash
sudo apt-get update
sudo apt-get install -y i2c-tools python3-pip
```

Run this to see if you have a connection (you're looking for there to be a 4a or 4b in the grid) 
- Try both -1 and -7:
```bash
sudo i2cdetect -y -r 1
sudo i2cdetect -y -r 7
```

Python required packages for drivers
```bash
# Install the hardware abstraction layer
pip3 install adafruit-blinka

# Install the BNO085 driver
pip3 install adafruit-circuitpython-bno08x
```

Then you must verify with a script
- Before running the main driver, verify Blinka is mapping the pins correctly. Create a file named test_blinka.py with the following code:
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
    print("Troubleshooting: Check permissions or try 'sudo' (though you should fix permissions instead).")
```