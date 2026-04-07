import time
import pickle
import os
import numpy as np

# Try catch statement to allow running this file from the ROS node and walk.py
try:
    from waddle.robot_components.rustypot_position_hwi import HWI
    from waddle.robot_components.onnx_infer import OnnxInfer
    from waddle.robot_components.raw_imu import Imu
    from waddle.robot_components.poly_reference_motion import PolyReferenceMotion
    from waddle.robot_components.xbox_controller import XBoxController
    from waddle.robot_components.feet_contacts import FeetContacts
    from waddle.robot_components.eyes import Eyes
    from waddle.robot_components.sounds import Sounds
    from waddle.robot_components.antennas import Antennas
    from waddle.robot_components.projector import Projector
    from waddle.robot_components.rl_utils import make_action_dict, LowPassActionFilter
    from waddle.robot_components.duck_config import DuckConfig
    from waddle.robot_components.emote_manager import EmoteManager
except ModuleNotFoundError:
    from robot_components.rustypot_position_hwi import HWI
    from robot_components.onnx_infer import OnnxInfer
    from robot_components.raw_imu import Imu
    from robot_components.poly_reference_motion import PolyReferenceMotion
    from robot_components.xbox_controller import XBoxController
    from robot_components.feet_contacts import FeetContacts
    from robot_components.eyes import Eyes
    from robot_components.sounds import Sounds
    from robot_components.antennas import Antennas
    from robot_components.projector import Projector
    from robot_components.rl_utils import make_action_dict, LowPassActionFilter
    from robot_components.duck_config import DuckConfig
    from robot_components.emote_manager import EmoteManager

class RLWalk:
    def __init__(
        self,
        onnx_model_path: str,
        duck_config_path: str = "./config/duck_config/duck_config.json",
        polynomial_coefficients_path: str = "./config/model/polynomial_coefficients.pkl",
        emotes_path: str = "./config/emotes",
        sounds_path: str = "./config/sounds",
        sound_volume: float = 0.5,
        serial_port: str = "/dev/ttyACM0",
        control_freq: float = 50,
        pid=[30, 0, 0],
        action_scale=0.25,
        commands=True,
        pitch_bias=0,
        save_obs=False,
        replay_obs=None,
        cutoff_frequency=None,
    ):

        self.duck_config = DuckConfig(config_json_path=duck_config_path)
        self.emotes_path = emotes_path
        self.pending_emote_path = None
        self.pending_emote_blocking = False
        self.current_emote_blocking = False
        self.current_emote_hold_pose = None
        self.current_emote_auto_resume_delay = None
        self.emote_resume_deadline = None
        self.sleep_restore_deadline = None
        self._prev_eye_blinking = None
        self._prev_eye_state = None
        self._party_time_led_flash_active = False
        self._party_time_led_flash_on = False
        self._party_time_led_flash_last_toggle_t = None
        self._prev_projector_state = None
        self.stand_hold_active = False
        self.stand_hold_transition_duration = 0.8
        self.stand_hold_transition_start_t = None
        self.stand_hold_start_pose = None
        self.sound_volume_step = 0.05
        self.sound_volume = max(0.0, min(1.0, float(sound_volume)))

        self.commands = commands
        self.pitch_bias = pitch_bias

        self.onnx_model_path = onnx_model_path
        self.policy = OnnxInfer(self.onnx_model_path, awd=True)

        self.num_dofs = 14
        self.max_motor_velocity = 5.24  # rad/s

        # Control
        self.control_freq = control_freq
        self.pid = pid

        self.save_obs = save_obs
        if self.save_obs:
            self.saved_obs = []

        self.replay_obs = replay_obs
        if self.replay_obs is not None:
            self.replay_obs = pickle.load(open(self.replay_obs, "rb"))

        self.action_filter = None
        if cutoff_frequency is not None:
            self.action_filter = LowPassActionFilter(
                self.control_freq, cutoff_frequency
            )

        self.hwi = HWI(self.duck_config, serial_port)

        self.start()

        self.imu = Imu(
            sampling_freq=int(self.control_freq),
            user_pitch_bias=self.pitch_bias,
        )

        self.feet_contacts = FeetContacts()

        self.emote_manager = EmoteManager()
        self.emotes_active = False

        # Scales
        self.action_scale = action_scale

        self.last_action = np.zeros(self.num_dofs)
        self.last_last_action = np.zeros(self.num_dofs)
        self.last_last_last_action = np.zeros(self.num_dofs)

        self.init_pos = list(self.hwi.init_pos.values())

        self.motor_targets = np.array(self.init_pos.copy())
        self.prev_motor_targets = np.array(self.init_pos.copy())

        self.last_commands = [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0]

        self.paused = self.duck_config.start_paused

        self.command_freq = 20  # hz
        if self.commands:
            self.xbox_controller = XBoxController(self.command_freq)

        self.PRM = PolyReferenceMotion(polynomial_coefficients_path)
        self.imitation_i = 0
        self.imitation_phase = np.array([0, 0])
        self.phase_frequency_factor = 1.0
        self.phase_frequency_factor_offset = (
            self.duck_config.phase_frequency_factor_offset
        )

        # For timing the control loop and action filtering
        self.loop_i = 0
        self.filter_start_t = time.time()
        self._stopped = False

        # Optional expression features
        if self.duck_config.eyes:
            self.eyes = Eyes()
        if self.duck_config.projector:
            self.projector = Projector()
        if self.duck_config.speaker:
            self.sounds = Sounds(
                volume=self.sound_volume, sound_directory=sounds_path
            )
        if self.duck_config.antennas:
            self.antennas = Antennas()

    def set_sound_volume(self, volume):
        self.sound_volume = max(0.0, min(5.0, float(volume)))

        if self.duck_config.speaker:
            self.sounds.set_volume(self.sound_volume)

    def adjust_sound_volume(self, delta):
        old_volume = self.sound_volume
        self.set_sound_volume(old_volume + delta)
        if self.sound_volume != old_volume:
            print(f"Sound volume set to {self.sound_volume:.2f}")

    def get_obs(self):

        imu_data = self.imu.get_data()

        dof_pos = self.hwi.get_present_positions(
            ignore=[
                "left_antenna",
                "right_antenna",
            ]
        )  # rad

        dof_vel = self.hwi.get_present_velocities(
            ignore=[
                "left_antenna",
                "right_antenna",
            ]
        )  # rad/s

        if dof_pos is None or dof_vel is None:
            return None

        if len(dof_pos) != self.num_dofs:
            print(f"ERROR len(dof_pos) != {self.num_dofs}")
            return None

        if len(dof_vel) != self.num_dofs:
            print(f"ERROR len(dof_vel) != {self.num_dofs}")
            return None

        cmds = self.last_commands

        feet_contacts = self.feet_contacts.get()

        obs = np.concatenate(
            [
                imu_data["gyro"],
                imu_data["accelero"],
                cmds,
                dof_pos - self.init_pos,
                dof_vel * 0.05,
                self.last_action,
                self.last_last_action,
                self.last_last_last_action,
                self.motor_targets,
                feet_contacts,
                self.imitation_phase,
            ]
        )

        return obs

    def start(self):
        kps = [self.pid[0]] * 14
        kds = [self.pid[2]] * 14

        # lower head kps
        kps[5:9] = [8, 8, 8, 8]

        self.hwi.set_kps(kps)
        self.hwi.set_kds(kds)
        self.hwi.turn_on()

        time.sleep(2)

    def get_phase_frequency_factor(self, x_velocity):

        max_phase_frequency = 1.2
        min_phase_frequency = 1.0

        # Perform linear interpolation
        freq = min_phase_frequency + (abs(x_velocity) / 0.15) * (
            max_phase_frequency - min_phase_frequency
        )

        return freq

    def play_pending_emote(self):
        """
        Plays the pending emote in the control loop using the emote manager.
        """
        current_pos_array = self.hwi.get_present_positions()
        if current_pos_array is not None:
            joint_names = list(self.hwi.joints.keys())
            current_pos_dict = dict(zip(joint_names, current_pos_array))
            self.emote_manager.play(self.pending_emote_path, current_pos_dict)
            self.current_emote_blocking = self.pending_emote_blocking
            self.emote_resume_deadline = None
            self.current_emote_hold_pose = current_pos_dict.copy() if self.pending_emote_blocking else None
            self.pending_emote_blocking = False

    def _stand_hold_ready_for_emote(self):
        return self.stand_hold_active and self.stand_hold_transition_start_t is None

    def _maybe_clear_stand_hold_after_emote(self):
        if self.emote_resume_deadline is None:
            return

        if time.time() < self.emote_resume_deadline:
            return

        self.emote_resume_deadline = None
        self.current_emote_auto_resume_delay = None
        self.clear_stand_hold()

    def _apply_emote_overrides(self, action_dict):
        """
        Apply active emote outputs on top of a provided base action dictionary.
        """
        if not self.emote_manager.playing:
            return action_dict

        if self.current_emote_blocking:
            if self.current_emote_hold_pose is not None:
                action_dict = self.current_emote_hold_pose.copy()
            else:
                action_dict = make_action_dict(self.init_pos.copy(), list(self.hwi.joints.keys()))

        dt = 1.0 / self.control_freq
        emote_overrides = self.emote_manager.step(dt, action_dict)

        for joint_name, position in emote_overrides.items():
            action_dict[joint_name] = position

        if not self.emote_manager.playing:
            if self.current_emote_blocking and self.current_emote_auto_resume_delay is not None:
                self.emote_resume_deadline = time.time() + self.current_emote_auto_resume_delay
            self.current_emote_blocking = False
            self.current_emote_hold_pose = None

        return action_dict

    def request_stand_hold(self):
        """
        Stop locomotion, transition to turn-on pose, and remain standing.
        Emote requests are still processed while in this mode.
        """
        current_pos_array = self.hwi.get_present_positions()
        if current_pos_array is None:
            return False, "Could not read current joint positions"

        self.stand_hold_start_pose = np.array(current_pos_array)
        self.stand_hold_transition_start_t = time.time()
        self.stand_hold_active = True
        self.paused = False
        self.last_commands = [0.0] * 7

        return True, "Stand hold requested"

    def clear_stand_hold(self):
        current_pos_array = self.hwi.get_present_positions()
        if current_pos_array is not None:
            current_pose = np.array(current_pos_array)
            self.motor_targets = current_pose.copy()
            self.prev_motor_targets = current_pose.copy()
            self.last_action = np.zeros(self.num_dofs)
            self.last_last_action = np.zeros(self.num_dofs)
            self.last_last_last_action = np.zeros(self.num_dofs)
            if self.action_filter is not None:
                self.action_filter.last_action = current_pose.copy()
                self.action_filter.current_action = current_pose.copy()
                self.filter_start_t = time.time()

        self.stand_hold_active = False
        self.stand_hold_transition_start_t = None
        self.stand_hold_start_pose = None
        self.emote_resume_deadline = None
        self.current_emote_auto_resume_delay = None

    def _get_stand_hold_action_dict(self):
        target_pose = np.array(self.init_pos.copy())

        if (
            self.stand_hold_transition_start_t is not None
            and self.stand_hold_start_pose is not None
        ):
            elapsed = time.time() - self.stand_hold_transition_start_t
            alpha = min(1.0, elapsed / self.stand_hold_transition_duration)
            blended = (1.0 - alpha) * self.stand_hold_start_pose + alpha * target_pose
            if alpha >= 1.0:
                self.stand_hold_transition_start_t = None
                self.stand_hold_start_pose = None
            target_pose = blended

        return make_action_dict(target_pose, list(self.hwi.joints.keys()))

    def request_emote(self, emote_name, blocking=False, auto_resume_delay=1.0):
        """
        Sets emote to the next pending emote to be played in the control loop.
        It is designed this way to allow the ROS node to allow other nodes to request emotes.
        """
        if self.emote_manager.playing or self.pending_emote_path is not None:
            return False, "Another emote is already queued or playing"

        emote_file = os.path.join(self.emotes_path, f"{emote_name}.json")
        if not os.path.exists(emote_file):
            return False, f"Emote file does not exist: {emote_file}"

        if not self.stand_hold_active:
            accepted, reason = self.request_stand_hold()
            if not accepted:
                return False, reason

        self.pending_emote_path = emote_file
        self.pending_emote_blocking = blocking
        self.current_emote_auto_resume_delay = auto_resume_delay

        print(f"Emote requested: {emote_name}")
        return True, f"Queued emote '{emote_name}'"

    def request_picture(self):
        """
        Trigger picture feedback: camera shutter sound and a brief projector flicker.
        """
        if not self.duck_config.speaker:
            return False, "Speaker is disabled in duck config"
        if not self.duck_config.projector:
            return False, "Projector is disabled in duck config"

        self.sounds.play("camera.wav")

        # Quick on/off flicker sequence to simulate capture feedback.
        for _ in range(2):
            self.projector.switch()
            time.sleep(0.08)
            self.projector.switch()

            time.sleep(0.25)

            self.projector.switch()
            time.sleep(0.08)
            self.projector.switch()

            time.sleep(0.10)

            self.projector.switch()
            time.sleep(0.08)
            self.projector.switch()

            self.projector.switch()
            time.sleep(0.08)
            self.projector.switch()

            time.sleep(0.25)

            self.projector.switch()
            time.sleep(0.08)
            self.projector.switch()            

        return True, "Picture feedback triggered"

    def request_party_time(self, play_music=False):
        """
        Trigger party time: play a sound and activate a light pattern for 30 seconds.
        """
        if not self.duck_config.speaker:
            return False, "Speaker is disabled in duck config"

        if play_music:
            self.sounds.play("staying_alive.wav")
        accepted, reason = self.request_emote("action/party_time", blocking=True)
        if not accepted:
            return False, reason

        self._start_party_time_led_flash()

        return True, "Party time triggered"

    def request_sleep(self):
        """
        Trigger sleep mode: play a sound and go limp for a specified duration.
        """
        if not self.duck_config.speaker:
            return False, "Speaker is disabled in duck config"

        accepted, reason = self.request_emote(
            "action/snore", blocking=True, auto_resume_delay=None
        )
        if not accepted:
            return False, reason

        self.sounds.play("snoring.wav")

        if self.duck_config.eyes:
            self._prev_eye_blinking = self.eyes.is_blinking
            self.eyes.is_blinking = False
            self.eyes._set_eyes(False)

        if self.duck_config.projector:
            self._prev_projector_state = self.projector.on
            self.projector.set_projector(False)

        self.sleep_restore_deadline = time.time() + 12.0

        return True, "Sleep mode triggered"

    def _restore_sleep_visuals_if_due(self):
        if self.sleep_restore_deadline is None or time.time() < self.sleep_restore_deadline:
            return

        if self.duck_config.eyes:
            if self._prev_eye_blinking is not None:
                self.eyes.is_blinking = self._prev_eye_blinking
            self.eyes._set_eyes(True)
            self._prev_eye_blinking = None

        if self.duck_config.projector:
            if self._prev_projector_state is not None:
                self.projector.set_projector(self._prev_projector_state)
            self._prev_projector_state = None

        self.sleep_restore_deadline = None

    def _start_party_time_led_flash(self):
        if not self.duck_config.eyes or self._party_time_led_flash_active:
            return

        self._prev_eye_blinking = self.eyes.is_blinking
        self._prev_eye_state = self.eyes.left_eye.value
        self.eyes.is_blinking = False
        self.eyes._set_eyes(True)

        self._party_time_led_flash_active = True
        self._party_time_led_flash_on = True
        self._party_time_led_flash_last_toggle_t = time.time()

    def _restore_party_time_leds(self):
        if not self.duck_config.eyes or not self._party_time_led_flash_active:
            return

        if self._prev_eye_blinking is not None:
            self.eyes.is_blinking = self._prev_eye_blinking
        if self._prev_eye_state is not None:
            self.eyes._set_eyes(self._prev_eye_state)

        self._prev_eye_blinking = None
        self._prev_eye_state = None
        self._party_time_led_flash_active = False
        self._party_time_led_flash_on = False
        self._party_time_led_flash_last_toggle_t = None

    def _update_party_time_led_flash(self):
        if not self.duck_config.eyes or not self._party_time_led_flash_active:
            return

        if not self.emote_manager.playing and self.pending_emote_path is None and not self.current_emote_blocking:
            self._restore_party_time_leds()
            return

        now = time.time()
        if self._party_time_led_flash_last_toggle_t is None:
            self._party_time_led_flash_last_toggle_t = now
            return

        if now - self._party_time_led_flash_last_toggle_t < 0.12:
            return

        self._party_time_led_flash_on = not self._party_time_led_flash_on
        self.eyes._set_eyes(self._party_time_led_flash_on)
        self._party_time_led_flash_last_toggle_t = now

    def step(self):
        if self._stopped:
            return False

        self._restore_sleep_visuals_if_due()
        self._update_party_time_led_flash()
        self._maybe_clear_stand_hold_after_emote()

        if self.pending_emote_path is not None and self._stand_hold_ready_for_emote():
            self.play_pending_emote()
            self.pending_emote_path = None

        left_trigger = 0
        right_trigger = 0
        t = time.time()

        if self.commands:
            self.last_commands, self.buttons, left_trigger, right_trigger = (
                self.xbox_controller.get_last_command()
            )
            if self.buttons.dpad_up.triggered:
                if self.emotes_active:
                    emotes = ["neck_dance", "retract_head", "sway_head", "tilt_head"]
                    random_emote = np.random.choice(emotes)

                    self.request_emote(f"neutral/{random_emote}", blocking=True)
                else:
                    self.phase_frequency_factor_offset += 0.05
                    print(
                        f"Phase frequency factor offset {round(self.phase_frequency_factor_offset, 3)}"
                    )

            if self.buttons.dpad_down.triggered:
                if self.emotes_active:
                    self.request_party_time(play_music=True)
                else:
                    self.phase_frequency_factor_offset -= 0.05
                    print(
                        f"Phase frequency factor offset {round(self.phase_frequency_factor_offset, 3)}"
                    )

            if self.buttons.dpad_left.triggered:
                if self.emotes_active:
                    self.request_sleep()
                elif self.duck_config.eyes:
                    self.eyes.toggle_blinking()
                    print(f"Blinking toggled: {self.eyes.is_blinking}")

            if self.buttons.dpad_right.triggered:
                if self.emotes_active:
                    emotes = ["squat_wiggle", "squat", "wiggle"]
                    random_emote = np.random.choice(emotes)

                    self.request_emote(f"neutral/{random_emote}", blocking=True)
                elif self.duck_config.projector:
                    self.projector.switch()

            if self.buttons.LB.triggered:
                self.adjust_sound_volume(-self.sound_volume_step)

            if self.buttons.RB.triggered:
                self.adjust_sound_volume(self.sound_volume_step)

            if self.buttons.LT.triggered:
                if self.stand_hold_active:
                    self.clear_stand_hold()
                    print("RESUME WALK")
                else:
                    accepted, reason = self.request_stand_hold()
                    if accepted:
                        print("STAND HOLD")
                    else:
                        print(f"Stand hold rejected: {reason}")

            if self.buttons.RT.triggered:
                print(f"RT pressed")

            if self.buttons.X.triggered:
                self.emotes_active = not self.emotes_active
                print(f"Emotes active: {self.emotes_active}")

            if self.buttons.B.triggered:
                if self.duck_config.speaker:
                    self.sounds.play_random_sound()

            if self.duck_config.antennas:
                if right_trigger == 0:
                    self.antennas.set_position_left(right_trigger + 0.1)
                else:
                    self.antennas.set_position_left(right_trigger -0.2)
                self.antennas.set_position_right(left_trigger)

            if self.buttons.A.triggered:
                self.paused = not self.paused
                if self.paused:
                    print("PAUSE")
                else:
                    print("UNPAUSE")

        if self.paused and not self.stand_hold_active:
            return True

        if self.stand_hold_active:
            action_dict = self._get_stand_hold_action_dict()
            action_dict = self._apply_emote_overrides(action_dict)
            self.hwi.set_position_all(action_dict)
            self.loop_i += 1
            took = time.time() - t
            if (1 / self.control_freq - took) < 0:
                print(
                    "Policy control budget exceeded by",
                    np.around(took - 1 / self.control_freq, 3),
                )
            return True

        obs = self.get_obs()
        if obs is None:
            return True

        self.imitation_i += 1 * (
            self.phase_frequency_factor + self.phase_frequency_factor_offset
        )
        self.imitation_i = self.imitation_i % self.PRM.nb_steps_in_period
        self.imitation_phase = np.array(
            [
                np.cos(self.imitation_i / self.PRM.nb_steps_in_period * 2 * np.pi),
                np.sin(self.imitation_i / self.PRM.nb_steps_in_period * 2 * np.pi),
            ]
        )

        if self.save_obs:
            self.saved_obs.append(obs)

        if self.replay_obs is not None:
            if self.loop_i < len(self.replay_obs):
                obs = self.replay_obs[self.loop_i]
            else:
                print("Replay observation list exhausted, stopping.")
                return False

        action = self.policy.infer(obs)

        self.last_last_last_action = self.last_last_action.copy()
        self.last_last_action = self.last_action.copy()
        self.last_action = action.copy()

        self.motor_targets = self.init_pos + action * self.action_scale

        if self.action_filter is not None:
            self.action_filter.push(self.motor_targets)
            filtered_motor_targets = self.action_filter.get_filtered_action()
            if time.time() - self.filter_start_t > 1: # give time to the filter to stabilize
                self.motor_targets = filtered_motor_targets

        self.prev_motor_targets = self.motor_targets.copy()

        head_motor_targets = self.last_commands[3:] + self.motor_targets[5:9]
        self.motor_targets[5:9] = head_motor_targets

        action_dict = make_action_dict(self.motor_targets, list(self.hwi.joints.keys()))
        action_dict = self._apply_emote_overrides(action_dict)

        self.hwi.set_position_all(action_dict)

        self.loop_i += 1

        took = time.time() - t
        # print("Full loop took", took, "fps : ", np.around(1 / took, 2))
        if (1 / self.control_freq - took) < 0:
            print(
                "Policy control budget exceeded by",
                np.around(took - 1 / self.control_freq, 3),
            )

        return True

    def shutdown(self):
        if self._stopped:
            return

        self._stopped = True
        if self.duck_config.antennas:
            self.antennas.stop()
        if self.duck_config.eyes:
            self.eyes.stop()
        if self.duck_config.projector:
            self.projector.stop()
        self.feet_contacts.stop()

        if self.save_obs:
            pickle.dump(self.saved_obs, open("robot_saved_obs.pkl", "wb"))
        print("TURNING OFF")

    def run(self):
        print("Starting")
        try:
            while True:
                t = time.time()
                if not self.step():
                    break
                took = time.time() - t
                time.sleep(max(0, 1 / self.control_freq - took))
        except KeyboardInterrupt:
            pass
        finally:
            self.shutdown()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--onnx_model_path", type=str, required=True)
    parser.add_argument("--polynomial_coefficients_path", type=str, required=False, default="./config/model/polynomial_coefficients.pkl")
    parser.add_argument("--emotes_path", type=str, required=False, default="./config/emotes")
    parser.add_argument(
        "--duck_config_path",
        type=str,
        required=False,
        default="./config/duck_config/duck_config.json",
    )
    parser.add_argument("-a", "--action_scale", type=float, default=0.25)
    parser.add_argument("-p", type=int, default=30)
    parser.add_argument("-i", type=int, default=0)
    parser.add_argument("-d", type=int, default=0)
    parser.add_argument("-c", "--control_freq", type=int, default=50)
    parser.add_argument("--pitch_bias", type=float, default=0, help="deg")
    parser.add_argument(
        "--commands",
        action="store_true",
        default=True,
        help="external commands, keyboard or gamepad. Launch control_server.py on host computer",
    )
    parser.add_argument(
        "--save_obs",
        type=str,
        required=False,
        default=False,
        help="save the run's observations",
    )
    parser.add_argument(
        "--replay_obs",
        type=str,
        required=False,
        default=None,
        help="replay the observations from a previous run (can be from the robot or from mujoco)",
    )
    parser.add_argument("--cutoff_frequency", type=float, default=None)
    parser.add_argument("--sound_volume", type=float, default=0.5)

    args = parser.parse_args()
    pid = [args.p, args.i, args.d]

    print("Done parsing args")
    rl_walk = RLWalk(
        args.onnx_model_path,
        polynomial_coefficients_path=args.polynomial_coefficients_path,
        emotes_path=args.emotes_path,
        duck_config_path=args.duck_config_path,
        action_scale=args.action_scale,
        pid=pid,
        control_freq=args.control_freq,
        commands=args.commands,
        pitch_bias=args.pitch_bias,
        save_obs=args.save_obs,
        replay_obs=args.replay_obs,
        cutoff_frequency=args.cutoff_frequency,
        sound_volume=args.sound_volume,
    )
    print("Done instantiating RLWalk")
    rl_walk.run()