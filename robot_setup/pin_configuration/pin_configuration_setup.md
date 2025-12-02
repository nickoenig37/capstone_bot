# How To Setup a New Pin Configuration
1. Create a dts file/modify the existing one, `waddle_pin_configuration.dts`, and add the respective pin configurations
    - Instructions for how to set a GPIO pin to in/out/bi-directional is commented in `waddle_pin_configuration.dts`
    - It is most likely best to create a new one everytime with a different name to not overwrite the last one if it errors out
2. Run the following to create a `.dtbo` file:

    `dtc -O dtb -o waddle_pin_configuration.dtbo <file_name>.dts`

    OR for the existing file:

    `dtc -O dtb -o waddle_pin_configuration.dtbo waddle_pin_configuration.dts`

3. Run the following to move the `.dtbo` file to the `/boot` directory:

    `sudo cp <file_name>.dtbo /boot`

    OR for the existing file:

    `sudo cp waddle_pin_configuration.dtbo /boot`

4. Run the following to open the GPIO configuration GUI, and load in the new pin configuration:

    `sudo /opt/nvidia/jetson-io/jetson-io.py`

    - Select `Configure Jetson 40pin Header`
    - Select `Configure for compatible hardware`
    - Select your configuration, which is the overlay name you provided in the `.dts` file
        - If an error occurs, this means that there is something wrong with the `.dts` file. Changes must be made to it and all steps starting from 2 must be repeated.
    - Select `Save pin changes`
    - Select `Save and reboot to reconfigure pins`
    - The Jetson will now reboot with the new configuration, and you can test them!