import Jetson.GPIO as GPIO
import Jetson.GPIO.gpio_pin_data as pin_data
import mmap
import os
import sys

# Constants copied from the Jetson.GPIO library
_GPIO_IN_OUT_MASK = (1 << 6) | (1 << 4)
_MAP_MASK = mmap.PAGESIZE - 1

# Class copied from the Jetson.GPIO library to parse PADCTL registers
class PadCtlRegister:
    """
    Simple dataclass for parsing the value of a PADCTL register.\n
    bit 1:0 reserved\n
    bit 3:2 pull up/down 0=none; 1=down; 2=up; 3=reserved\n
    bit 4 tristate config 0=passthrough; 1=tristate\n
    bit 6 input/output 0=output; 1=input\n
    bit 10 gpio/sfio 0=gpio; 1=sfio\n
    bit 12 schmt 0=disabled; 1=enable
    """
    is_gpio: bool
    is_input: bool
    is_tristate: bool

    def __init__(self, value: int):
        self.is_gpio = (value & (1 << 10)) == 0
        self.is_input = (value & (1 << 6)) != 0
        self.is_tristate = (value & (1 << 4)) != 0

    @property
    def is_bidi(self) -> bool:
        return self.is_input and not self.is_tristate

def verify_pin_mode(pin, expected_mode, board_mode):
    """
    When setting a pins mode through software, this doesn't actually change the hardware pinmux settings. This function
    checks the actual physical register (PADCTL) for the given pin, checking against the mode the user expects it to be
    to see if they match. If they don't match, the system is interrupted, and an error message is printed with info on
    the mismatch, and instructions on how to fix the issue temporarily.
    
    Args:
        pin (int): The board pin number to check
        expected_mode (GPIO.IN or GPIO.OUT): The expected mode for the pin that the user expects it to be in
        board_mode (GPIO.BOARD or GPIO.BCM or GPIO.CVM or GPIO.TEGRA_SOC): The GPIO board mode the user has set
    """
    if os.geteuid() != 0:
        raise PermissionError("Root permissions are required to read hardware registers for pinmux verification.")
    elif board_mode != GPIO.BOARD: # Only supporting BOARD mode as there is no need to be using other modes for the Jetson
        raise ValueError("Pinmux checks can only be performed in BOARD mode.")

    # Get the pin definitions for the current board mode, which contains every GPIO pin and their current mode
    pin_defs = pin_data.get_data()[2]["BOARD"]
    if pin not in pin_defs:
        raise ValueError("The pin to verify against is not found in the board's pin definitions.")

    # Get the channel info for the given pin, which contains the register address which has the pinmux settings
    ch_info = pin_defs[pin]

    # Get the register address of the PADCTL register for the given pin
    reg_address = getattr(ch_info, 'reg_addr', None)
    if reg_address is None:
        raise NotImplementedError("Pinmux checks not implemented for current device.")

    # Copied from the Jetson.GPIO library to read the PADCTL register value and decide if it matches the expected mode
    mem_fd = -1
    try:
        mem_fd = os.open('/dev/mem', os.O_RDONLY | os.O_SYNC)
        reg_page_start = reg_address & ~_MAP_MASK
        reg_page_offset = reg_address - reg_page_start

        # Map 2 pages of /dev/mem starting from the page where the register starts to handle registers across the page boundary
        with mmap.mmap(mem_fd, length=mmap.PAGESIZE * 2, flags=mmap.MAP_SHARED, prot=mmap.PROT_READ, offset=reg_page_start) as devmem:
            reg_value = int.from_bytes(devmem[reg_page_offset:reg_page_offset + 4], byteorder=sys.byteorder)
            reg = PadCtlRegister(reg_value)
            
            # If the register is in a bidrectional state (input enabled, no tristate) we can skip the checks
            if reg.is_bidi:
                return
            
            is_out = expected_mode == GPIO.OUT
            # If user sets direction to input, but register is output, warn user
            if not is_out and not reg.is_input:
                corrected_input = reg_value | _GPIO_IN_OUT_MASK
                raise ValueError(f"User requested INPUT for pin {ch_info.channel}, but it is set to OUTPUT in pinmux. This can be resolved (until next restart) by running: sudo busybox devmem 0x{reg_address:X} w 0x{corrected_input:X}")
            
            # Same as above, but for when user requests output
            if is_out and reg.is_input:
                corrected_output = reg_value & ~_GPIO_IN_OUT_MASK
                raise ValueError(f"User requested OUTPUT for pin {ch_info.channel}, but it is set to INPUT in pinmux. This can be resolved (until next restart) by running: sudo busybox devmem 0x{reg_address:X} w 0x{corrected_output:X}")

    except (OSError, IOError) as e:
        raise PermissionError('Could not open /dev/mem for pinmux check. If you want pinmux checks, make sure your user has permissions to read /dev/mem and that it exists. Error: ' + str(e))
    finally:
        if mem_fd != -1:
            os.close(mem_fd)