import time
import board
import busio
import numpy as np
import threading
from queue import Queue
from scipy.spatial.transform import Rotation as R

from adafruit_bno08x import (
    BNO_REPORT_ACCELEROMETER,
    BNO_REPORT_GYROSCOPE,
    BNO_REPORT_ROTATION_VECTOR,
    BNO_REPORT_MAGNETOMETER,
)
from adafruit_bno08x.i2c import BNO08X_I2C

class Imu:
    def __init__(
        self, 
        sampling_freq, 
        user_pitch_bias=0, 
        calibrate=False, 
        upside_down=True
    ):
        self.sampling_freq = sampling_freq
        self.user_pitch_bias = user_pitch_bias
        
        # 1. Hardware Setup (Jetson Safe)
        # Using 100kHz to prevent clock stretching errors common on Jetson
        try:
            self.i2c = busio.I2C(board.SCL, board.SDA, frequency=100000)
        except Exception as e:
            print(f"[FATAL] I2C Init failed: {e}")
            raise e

        self.bno = BNO08X_I2C(self.i2c, address=0x4A)

        # 2. Enable Reports
        report_interval = int((1 / self.sampling_freq) * 1_000_000)
        self.bno.enable_feature(BNO_REPORT_ACCELEROMETER, report_interval)
        self.bno.enable_feature(BNO_REPORT_GYROSCOPE, report_interval)

        if calibrate:
            self.bno.enable_feature(BNO_REPORT_MAGNETOMETER, report_interval)
            print("[IMU] Calibration mode enabled. Perform figure-8s.")
            self.bno.begin_calibration()

        # 3. Pre-calculate Orientation Correction
        # This rotation matrix aligns the SENSOR frame to the ROBOT frame
        self.correction_rot = R.from_matrix(np.eye(3))
        
        if upside_down:
            # Rotate 180 degrees around X axis
            self.correction_rot = R.from_euler("x", 180, degrees=True)
            
        # Add pitch bias if strictly necessary for frame alignment
        if user_pitch_bias != 0:
            bias_rot = R.from_euler("y", user_pitch_bias, degrees=True)
            self.correction_rot = self.correction_rot * bias_rot

        # 4. State Management
        self.last_imu_data = {
            "gyro": np.zeros(3),
            "accelero": np.zeros(3)
        }
        self.imu_queue = Queue(maxsize=1)
        self.running = True
        
        # Start Worker
        self.worker_thread = threading.Thread(target=self.imu_worker, daemon=True)
        self.worker_thread.start()
        
        # Warmup
        time.sleep(0.5)

    def imu_worker(self):
        while self.running:
            start_time = time.time()
            try:
                # Read Raw Data
                accel_raw = self.bno.acceleration # x, y, z
                gyro_raw = self.bno.gyro         # x, y, z
                
                if accel_raw is None or gyro_raw is None:
                    continue

                # Convert to numpy
                accel_vec = np.array(accel_raw)
                gyro_vec = np.array(gyro_raw)

                # CRITICAL: Rotate vectors to match Robot Frame
                # If we didn't do this, upside_down would only fix the quaternion,
                # but the Policy would see gravity inverted.
                accel_robot = self.correction_rot.apply(accel_vec)
                gyro_robot = self.correction_rot.apply(gyro_vec)

                data = {
                    "gyro": gyro_robot,
                    "accelero": accel_robot, # Key must match walk.py
                }

                # Non-blocking put (drop old data if full)
                if self.imu_queue.full():
                    try: self.imu_queue.get_nowait()
                    except: pass
                self.imu_queue.put(data)

            except OSError as e:
                # Handle Jetson I2C Clock Stretching (Errno 121)
                if e.errno == 121:
                    continue
                print(f"[IMU ERROR] {e}")
            except Exception as e:
                print(f"[IMU ERROR] {e}")

            # Rate Limiting
            elapsed = time.time() - start_time
            sleep_time = max(0, (1.0 / self.sampling_freq) - elapsed)
            time.sleep(sleep_time)

    def get_data(self):
        try:
            self.last_imu_data = self.imu_queue.get_nowait()
        except:
            pass # Return last known good data if queue is empty
        return self.last_imu_data

    def close(self):
        self.running = False
        self.worker_thread.join()

if __name__ == "__main__":
    # Test script
    imu = Imu(50, upside_down=False) # Change to True if your hardware requires it
    try:
        while True:
            data = imu.get_data()

            # Unpack values for individual formatting
            gx, gy, gz = data['gyro']
            ax, ay, az = data['accelero']

            # Right align, total fixed width of 7, always show 3 decimal places
            formatted_gyro = f"[{gx:>7.3f}, {gy:>7.3f}, {gz:>7.3f}]"
            formatted_accel = f"[{ax:>7.3f}, {ay:>7.3f}, {az:>7.3f}]"

            # end='\r' is used to overwrite the same line, remove if multiple lines wanted
            print(f"Gyro: {formatted_gyro} | Accel: {formatted_accel}", end="\r")
            
            time.sleep(0.1)
    except KeyboardInterrupt:
        imu.close()