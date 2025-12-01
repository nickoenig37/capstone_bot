import board
import busio
import numpy as np
import threading
import time
from queue import Queue
from scipy.spatial.transform import Rotation as R

# Requirement: pip3 install adafruit-circuitpython-bno08x
from adafruit_bno08x import (
    BNO_REPORT_ROTATION_VECTOR,
    BNO_REPORT_ACCELEROMETER,
    BNO_REPORT_GYROSCOPE,
    BNO_REPORT_MAGNETOMETER,
)
from adafruit_bno08x.i2c import BNO08X_I2C

class Imu:
    def __init__(
        self, sampling_freq, user_pitch_bias=0, calibrate=False, upside_down=True
    ):
        self.sampling_freq = sampling_freq
        self.user_pitch_bias = user_pitch_bias
        self.upside_down = upside_down
        
        # Jetson I2C often needs a lower frequency (100kHz) to handle the BNO085's 
        # clock stretching without throwing Remote I/O errors.
        try:
            self.i2c = busio.I2C(board.SCL, board.SDA, frequency=100000)
        except Exception as e:
            print(f"[FATAL] I2C Init failed: {e}")
            print("Check 'sudo i2cdetect -y -r 1' or '7' to verify bus number.")
            raise e

        # Explicitly using 0x4A as confirmed by your i2cdetect
        self.bno = BNO08X_I2C(self.i2c, address=0x4A) 

        # Enable Feature Reports
        # BNO085 requires explicit subscription to data streams.
        # Interval is in microseconds.
        report_interval = int((1 / self.sampling_freq) * 1_000_000)
        
        print("Enabling BNO085 Reports...")
        self.bno.enable_feature(BNO_REPORT_ROTATION_VECTOR, report_interval)
        self.bno.enable_feature(BNO_REPORT_ACCELEROMETER, report_interval)
        self.bno.enable_feature(BNO_REPORT_GYROSCOPE, report_interval)
        
        # Enable Magnetometer solely for calibration status monitoring
        self.bno.enable_feature(BNO_REPORT_MAGNETOMETER, report_interval)

        # Calibration
        # BNO085 auto-calibrates (DCD) if enabled. 
        # We trigger it here if requested.
        if calibrate:
            print("--------------------------------------")
            print("CALIBRATION MODE STARTING")
            print("Rotate the robot/sensor in Figure-8 motions now.")
            print("--------------------------------------")
            self.bno.begin_calibration()
            # We don't block here; we let the worker thread report status.

        # Pre-calculate rotations to save CPU cycles in the loop
        # Pitch bias (user offset)
        self.bias_quat = R.from_euler("y", self.user_pitch_bias, degrees=True).as_quat()
        # Upside down correction (180 deg rotation around X axis)
        self.upside_down_quat = R.from_euler("x", 180, degrees=True).as_quat()

        self.last_imu_data = None
        self.imu_queue = Queue(maxsize=1)
        self.running = True
        
        self.worker_thread = threading.Thread(target=self.imu_worker, daemon=True)
        self.worker_thread.start()
        
        # Warmup delay to let I2C settle
        time.sleep(0.5)

    def imu_worker(self):
        while self.running:
            start_time = time.time()
            try:
                # 1. Read Raw Data (Scalar Last: x, y, z, w)
                # BNO library returns (i, j, k, real) -> (x, y, z, w)
                quat_raw = self.bno.quaternion 
                gyro_raw = self.bno.gyro 
                accel_raw = self.bno.acceleration
                
                # Check Calibration Status (0-3, 3 is best)
                # This is useful for your initial setup.
                calib_stat = self.bno.calibration_status

                if quat_raw is None:
                    continue
                
                q_current = np.array(quat_raw)

                # 2. Apply Upside Down Correction (Software)
                if self.upside_down:
                    # q_new = q_current * q_correction
                    r_current = R.from_quat(q_current)
                    r_fix = R.from_quat(self.upside_down_quat)
                    q_current = (r_current * r_fix).as_quat()

                # 3. Apply Pitch Bias
                r_current = R.from_quat(q_current)
                r_bias = R.from_quat(self.bias_quat)
                final_quat = (r_current * r_bias).as_quat()

                # 4. Package Data
                data_packet = {
                    "quat": final_quat,      # (x, y, z, w)
                    "gyro": np.array(gyro_raw),
                    "accel": np.array(accel_raw),
                    "calib": calib_stat
                }

                if self.imu_queue.full():
                    try: self.imu_queue.get_nowait()
                    except: pass
                self.imu_queue.put(data_packet)

            except OSError as e:
                # Handle Jetson I2C Clock Stretching
                if e.errno == 121:
                    # Remote I/O Error - Sensor was busy
                    continue
                else:
                    print(f"[IMU ERROR] {e}")
            except Exception as e:
                print(f"[IMU ERROR] {e}")
                
            # Maintain Sampling Rate
            elapsed = time.time() - start_time
            sleep_time = max(0, (1.0 / self.sampling_freq) - elapsed)
            time.sleep(sleep_time)

    def get_data(self):
        try:
            self.last_imu_data = self.imu_queue.get_nowait()
        except:
            pass
        return self.last_imu_data

    def close(self):
        self.running = False
        self.worker_thread.join()

if __name__ == "__main__":
    # Initialize with calibration ON for first run
    imu = Imu(50, user_pitch_bias=0, calibrate=True, upside_down=False)
    
    try:
        while True:
            data = imu.get_data()
            if data is not None:
                # Print status
                q = np.round(data['quat'], 2)
                cal = data['calib']
                print(f"Quat: {q} | Calib Status: {cal} (3=Best)")
            
            time.sleep(0.1)
    except KeyboardInterrupt:
        imu.close()
        print("\nExiting...")