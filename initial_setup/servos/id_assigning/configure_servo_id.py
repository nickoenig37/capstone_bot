import sys
import os

if os.name == 'nt':
    import msvcrt
    def getch():
        return msvcrt.getch().decode()
else:
    import sys, tty, termios
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    def getch():
        try:
            tty.setraw(sys.stdin.fileno())
            ch = sys.stdin.read(1)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
        return ch

sys.path.append("..")
from STservo_sdk import *
from STservo_sdk.sts import sts     # [NEW IMPORT 1] Manually import the 'sts' class
from STservo_sdk.sts import STS_ID  # [NEW IMPORT 2] Manually import the 'STS_ID' register address

# Default setting
SCS_ID = 1          # The CURRENT ID of the servo you want to change
NEW_ID = 22         # The NEW ID you want to set
BAUDRATE = 1000000  # SCServo default baudrate
DEVICENAME = '/dev/ttyACM0' # Check which port is being used on your controller
                    # ex) Windows: "COM1"  Linux: "/dev/ttyUSB0" Mac: "/dev/tty.usbserial-*"


# Initialize PortHandler instance
portHandler = PortHandler(DEVICENAME)

# Initialize PacketHandler instance
# [FIX 1] Initialize the correct 'sts' class
packetHandler = sts(portHandler)

# Open port
if portHandler.openPort():
    print("Succeeded to open the port")
else:
    print("Failed to open the port")
    print("Press any key to terminate...")
    getch()
    quit()

# Set port baudrate
if portHandler.setBaudRate(BAUDRATE):
    print("Succeeded to set the baudrate")
else:
    print("Failed to set the baudrate")
    portHandler.closePort()
    quit()


# --- START OF CORRECTED LOGIC ---

print(f"Attempting to unlock servo {SCS_ID}...")
scs_comm_result, scs_error = packetHandler.unLockEprom(SCS_ID)
if scs_comm_result != COMM_SUCCESS:
    print("%s" % packetHandler.getTxRxResult(scs_comm_result))
elif scs_error != 0:
    print("%s" % packetHandler.getRxPacketError(scs_error))
    getch()
    quit()
print(f"Servo {SCS_ID} unlocked.")


# [FIX 2] Use the correct register address 'STS_ID' (which is 5)
print(f"Attempting to write NEW_ID {NEW_ID} to servo {SCS_ID} at register 5...")
scs_comm_result, scs_error = packetHandler.write1ByteTxRx(SCS_ID, STS_ID, NEW_ID)
if scs_comm_result != COMM_SUCCESS:
    print("%s" % packetHandler.getTxRxResult(scs_comm_result))
else:
    # [FIX 3] Lock the servo with its NEW_ID
    print(f"Attempting to lock servo {NEW_ID} to save changes...")
    scs_comm_result, scs_error = packetHandler.LockEprom(NEW_ID)
    if scs_comm_result == COMM_SUCCESS:
        print(f"\nSuccess! Servo ID permanently changed from {SCS_ID} to {NEW_ID}.")
    else:
        print("\n[ERROR] ID was written but FAILED TO LOCK.")
        print("Servo ID may reset on power cycle.")
        print("%s" % packetHandler.getTxRxResult(scs_comm_result))

if scs_error != 0:
    print("%s" % packetHandler.getRxPacketError(scs_error))
    getch()
    quit()

# Close port
portHandler.closePort()