#!/usr/bin/env python3
"""
Person Tracking Node for Waddle Robot

Uses YOLOv8n-Pose to detect and track the closest person,
directing the robot's attention to their head/eyes.

State Machine:
    SEARCHING -> TRACKING -> LOST -> SEARCHING
    - SEARCHING: No target, selects the person with the largest bounding box
    - TRACKING: Locked onto a target, follows their head/eyes via IoU matching
    - LOST: Target disappeared, grace period before re-entering SEARCHING

Published Topics:
    ~/head_offset  (geometry_msgs/Point):
        x = normalized horizontal offset [-1, 1] (positive = right)
        y = normalized vertical offset [-1, 1] (positive = down)
        z = bounding box area (proxy for closeness)
    ~/tracking_active  (std_msgs/Bool):
        Whether a person is actively being tracked
    ~/state  (std_msgs/String):
        Current tracking state: "searching", "tracking", or "lost"
    ~/annotated_image  (sensor_msgs/Image):
        Debug visualization with bounding boxes, keypoints, and attention line
"""

import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from geometry_msgs.msg import Point
from std_msgs.msg import Bool, String
from cv_bridge import CvBridge
import ctypes
import glob
import os
import cv2
import numpy as np
from enum import Enum
import multiprocessing as mp
from queue import Empty
import time


def _preload_nvidia_user_cuda_libs() -> None:
    """Preload pip-installed NVIDIA shared libraries for Jetson user installs.

    This allows torch wheels to resolve dependencies like libcusparseLt without
    requiring system-wide ldconfig updates.
    """
    usersite = os.path.expanduser('~/.local/lib/python3.10/site-packages/nvidia')
    if not os.path.isdir(usersite):
        return

    lib_paths = []
    for subdir in ('cusparselt/lib',):
        p = os.path.join(usersite, subdir)
        if os.path.isdir(p):
            lib_paths.append(p)

    if not lib_paths:
        return

    # Keep existing paths first; append user CUDA paths for this process.
    current = os.environ.get('LD_LIBRARY_PATH', '')
    merged = ':'.join([p for p in [current, *lib_paths] if p])
    os.environ['LD_LIBRARY_PATH'] = merged

    # Proactively load shared libs so torch can resolve dependencies.
    for lib_dir in lib_paths:
        for so_path in sorted(glob.glob(os.path.join(lib_dir, '*.so*'))):
            try:
                ctypes.CDLL(so_path, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                pass


_preload_nvidia_user_cuda_libs()

try:
    import torch
    from torch.library import Library

    _torchvision_lib = Library('torchvision', 'DEF')
    _torchvision_lib.define('nms(Tensor dets, Tensor scores, float iou_threshold) -> Tensor')
except Exception:
    pass


def _install_torchvision_nms_shim() -> None:
    """Replace torchvision.ops.nms with a pure-PyTorch fallback if needed."""
    try:
        import torch
        import torchvision
    except Exception:
        return

    def _python_nms(boxes, scores, iou_threshold):
        if boxes.numel() == 0:
            return torch.empty((0,), dtype=torch.int64, device=boxes.device)

        x1, y1, x2, y2 = boxes.unbind(1)
        areas = (x2 - x1).clamp(min=0) * (y2 - y1).clamp(min=0)
        order = scores.argsort(descending=True)
        keep = []

        while order.numel() > 0:
            i = order[0]
            keep.append(i)
            if order.numel() == 1:
                break

            rest = order[1:]
            xx1 = torch.maximum(x1[i], x1[rest])
            yy1 = torch.maximum(y1[i], y1[rest])
            xx2 = torch.minimum(x2[i], x2[rest])
            yy2 = torch.minimum(y2[i], y2[rest])
            inter = (xx2 - xx1).clamp(min=0) * (yy2 - yy1).clamp(min=0)
            union = areas[i] + areas[rest] - inter
            iou = inter / union.clamp(min=1e-6)
            order = rest[iou <= iou_threshold]

        return torch.stack(keep) if keep else torch.empty((0,), dtype=torch.int64, device=boxes.device)

    torchvision.ops.nms = _python_nms


_install_torchvision_nms_shim()

from ultralytics import YOLO


def _serialize_detections(detections: list[dict]) -> list[dict]:
    serializable = []
    for det in detections:
        serializable.append({
            'bbox': det['bbox'].tolist() if isinstance(det['bbox'], np.ndarray) else det['bbox'],
            'confidence': float(det['confidence']),
            'keypoints': det['keypoints'].tolist() if isinstance(det['keypoints'], np.ndarray) else det['keypoints'],
            'area': float(det['area']),
        })
    return serializable


def _deserialize_detections(detections: list[dict]) -> list[dict]:
    parsed = []
    for det in detections:
        parsed.append({
            'bbox': np.asarray(det['bbox'], dtype=np.float32),
            'confidence': float(det['confidence']),
            'keypoints': None if det['keypoints'] is None else np.asarray(det['keypoints'], dtype=np.float32),
            'area': float(det['area']),
            'distance_m': None if det.get('distance_m') is None else float(det['distance_m']),
        })
    return parsed


def _gpu_inference_worker(input_queue, output_queue, model_path, conf_threshold, device):
    """Run YOLO inference in a separate process to isolate TensorRT/CUDA crashes."""
    model = YOLO(model_path, task='pose')

    while True:
        item = input_queue.get()
        if item is None:
            break

        frame = item
        inference_kwargs = dict(conf=conf_threshold, verbose=False)
        if device:
            inference_kwargs['device'] = device

        results = model(frame, **inference_kwargs)

        detections = []
        result = results[0]
        if result.boxes is not None and len(result.boxes) > 0:
            boxes = result.boxes.xyxy.cpu().numpy()
            confs = result.boxes.conf.cpu().numpy()
            classes = result.boxes.cls.cpu().numpy()
            keypoints = (result.keypoints.data.cpu().numpy()
                         if result.keypoints is not None else None)

            for i in range(len(boxes)):
                if int(classes[i]) != 0:
                    continue
                bbox = boxes[i]
                detections.append({
                    'bbox': bbox,
                    'confidence': float(confs[i]),
                    'keypoints': keypoints[i] if keypoints is not None else None,
                    'area': float((bbox[2] - bbox[0]) * (bbox[3] - bbox[1])),
                })

        if output_queue.full():
            try:
                output_queue.get_nowait()
            except Empty:
                pass
        output_queue.put(_serialize_detections(detections))


# ---------------------------------------------------------------------------
# COCO Pose keypoint indices
# ---------------------------------------------------------------------------
NOSE = 0
LEFT_EYE = 1
RIGHT_EYE = 2
LEFT_EAR = 3
RIGHT_EAR = 4
LEFT_SHOULDER = 5
RIGHT_SHOULDER = 6

# Skeleton pairs for drawing (face/upper‐body only for clarity)
SKELETON_PAIRS = [
    (LEFT_EYE, RIGHT_EYE),
    (LEFT_EYE, NOSE),
    (RIGHT_EYE, NOSE),
    (LEFT_EAR, LEFT_EYE),
    (RIGHT_EAR, RIGHT_EYE),
    (LEFT_SHOULDER, RIGHT_SHOULDER),
    (NOSE, LEFT_SHOULDER),
    (NOSE, RIGHT_SHOULDER),
]


class TrackingState(Enum):
    SEARCHING = "searching"
    TRACKING = "tracking"
    LOST = "lost"


class PersonTrackingNode(Node):
    """ROS 2 node that detects the closest person and tracks their head."""

    def __init__(self):
        super().__init__('person_tracking_node')

        # ---- Declare ROS parameters ----
        self.declare_parameter('camera_index', 0)
        self.declare_parameter('model_path', '/person_tracking/src/yolov8n-pose.pt')
        self.declare_parameter('confidence_threshold', 0.5)
        self.declare_parameter('frame_width', 640)
        self.declare_parameter('frame_height', 480)
        self.declare_parameter('timer_period', 0.033)       # ~30 FPS target
        self.declare_parameter('iou_threshold', 0.3)
        self.declare_parameter('lost_timeout', 1.0)          # seconds
        self.declare_parameter('keypoint_confidence_threshold', 0.5)
        self.declare_parameter('publish_annotated_image', True)
        self.declare_parameter('show_display_window', False)  # local cv2.imshow window
        self.declare_parameter('device', '')                  # '' = auto, 'cpu', '0' for GPU
        self.declare_parameter('max_tracking_distance_m', 2.0)
        self.declare_parameter('camera_fx_px', 0.0)
        self.declare_parameter('camera_fy_px', 0.0)
        self.declare_parameter('camera_horizontal_fov_deg', 100.0)
        self.declare_parameter('camera_vertical_fov_deg', 49.5)
        self.declare_parameter('approx_person_height_m', 1.7)
        self.declare_parameter('interpupillary_distance_m', 0.063)
        self.declare_parameter('ear_span_m', 0.14)
        self.declare_parameter('attention_smoothing_alpha', 0.25)
        self.declare_parameter('target_switch_cooldown_sec', 0.7)
        self.declare_parameter('lost_scan_start_sec', 20.0)
        self.declare_parameter('lost_scan_max_duration_sec', 20.0)
        self.declare_parameter('lost_scan_frequency_hz', 0.12)
        self.declare_parameter('lost_scan_x_amplitude', 0.6)
        self.declare_parameter('lost_scan_y_offset', 0.0)
        self.declare_parameter('face_reacquire_delay_sec', 0.4)
        self.declare_parameter('face_reacquire_sweep_hz', 0.35)
        self.declare_parameter('face_reacquire_sweep_fraction', 0.08)
        self.declare_parameter('face_reacquire_above_shoulder_fraction', 0.30)
        self.declare_parameter('face_reacquire_bbox_top_fraction', 0.15)

        # ---- Read parameters ----
        camera_index = self.get_parameter('camera_index').value
        model_path = self.get_parameter('model_path').value
        self.conf_threshold = self.get_parameter('confidence_threshold').value
        frame_width = self.get_parameter('frame_width').value
        frame_height = self.get_parameter('frame_height').value
        timer_period = self.get_parameter('timer_period').value
        self.iou_threshold = self.get_parameter('iou_threshold').value
        self.lost_timeout = self.get_parameter('lost_timeout').value
        self.kp_conf_threshold = self.get_parameter('keypoint_confidence_threshold').value
        self.publish_viz = self.get_parameter('publish_annotated_image').value
        self.show_window = self.get_parameter('show_display_window').value
        requested_device = str(self.get_parameter('device').value).strip()
        self.device = self._resolve_inference_device(requested_device)
        self.max_tracking_distance_m = float(self.get_parameter('max_tracking_distance_m').value)
        self.camera_fx_px = float(self.get_parameter('camera_fx_px').value)
        self.camera_fy_px = float(self.get_parameter('camera_fy_px').value)
        self.camera_horizontal_fov_deg = float(self.get_parameter('camera_horizontal_fov_deg').value)
        self.camera_vertical_fov_deg = float(self.get_parameter('camera_vertical_fov_deg').value)
        self.approx_person_height_m = float(self.get_parameter('approx_person_height_m').value)
        self.interpupillary_distance_m = float(self.get_parameter('interpupillary_distance_m').value)
        self.ear_span_m = float(self.get_parameter('ear_span_m').value)
        self.attention_smoothing_alpha = float(self.get_parameter('attention_smoothing_alpha').value)
        self.target_switch_cooldown_sec = float(self.get_parameter('target_switch_cooldown_sec').value)
        self.lost_scan_start_sec = float(self.get_parameter('lost_scan_start_sec').value)
        self.lost_scan_max_duration_sec = float(self.get_parameter('lost_scan_max_duration_sec').value)
        self.lost_scan_frequency_hz = float(self.get_parameter('lost_scan_frequency_hz').value)
        self.lost_scan_x_amplitude = float(self.get_parameter('lost_scan_x_amplitude').value)
        self.lost_scan_y_offset = float(self.get_parameter('lost_scan_y_offset').value)
        self.face_reacquire_delay_sec = float(self.get_parameter('face_reacquire_delay_sec').value)
        self.face_reacquire_sweep_hz = float(self.get_parameter('face_reacquire_sweep_hz').value)
        self.face_reacquire_sweep_fraction = float(self.get_parameter('face_reacquire_sweep_fraction').value)
        self.face_reacquire_above_shoulder_fraction = float(
            self.get_parameter('face_reacquire_above_shoulder_fraction').value)
        self.face_reacquire_bbox_top_fraction = float(
            self.get_parameter('face_reacquire_bbox_top_fraction').value)

        # ---- Tracking robustness parameters ----
        self.declare_parameter('area_match_tolerance', 0.5)
        self.declare_parameter('distance_match_tolerance_m', 0.35)
        self.declare_parameter('closest_switch_ratio', 1.5)
        self.area_match_tolerance = self.get_parameter('area_match_tolerance').value
        self.distance_match_tolerance_m = float(self.get_parameter('distance_match_tolerance_m').value)
        self.closest_switch_ratio = self.get_parameter('closest_switch_ratio').value

        self.use_worker = self.device != 'cpu'
        self.model_path = model_path
        self.frame_width = frame_width
        self.frame_height = frame_height

        if self.use_worker:
            self.get_logger().info(f'Loading YOLOv8 Pose model in worker: {model_path}')
            from person_tracking.gpu_inference_worker import worker_main
            ctx = mp.get_context('spawn')
            self.inference_in_q = ctx.Queue(maxsize=1)
            self.inference_out_q = ctx.Queue(maxsize=1)
            self.worker_process = ctx.Process(
                target=worker_main,
                args=(self.inference_in_q, self.inference_out_q, model_path,
                      self.conf_threshold, self.device, self.frame_height,
                        self.max_tracking_distance_m, self.camera_fy_px,
                        self.camera_vertical_fov_deg,
                      self.approx_person_height_m),
                daemon=True,
            )
            self.worker_process.start()
            self.model = None
            self.get_logger().info('GPU inference worker started')
        else:
            self.get_logger().info(f'Loading YOLOv8 Pose model: {model_path}')
            self.model = YOLO(model_path, task='pose')
            self.get_logger().info('Model loaded successfully')

        # ---- Open camera ----
        self.cap = cv2.VideoCapture(camera_index)
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, frame_width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, frame_height)
        if not self.cap.isOpened():
            self.get_logger().error(f'Failed to open camera at index {camera_index}')
            raise RuntimeError('Camera initialisation failed')
        actual_w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        actual_h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        self.get_logger().info(
            f'Camera opened – index {camera_index}, resolution {actual_w}x{actual_h}')

        # ---- CV Bridge ----
        self.bridge = CvBridge()

        # ---- Publishers ----
        self.head_offset_pub = self.create_publisher(
            Point, '~/head_offset', 10)
        self.tracking_active_pub = self.create_publisher(
            Bool, '~/tracking_active', 10)
        self.tracking_state_pub = self.create_publisher(
            String, '~/state', 10)
        self.annotated_image_pub = self.create_publisher(
            Image, '~/annotated_image', 10)
        self.face_visible_pub = self.create_publisher(
            Bool, '~/face_visible', 10)

        # ---- Tracking state ----
        self.state = TrackingState.SEARCHING
        self.target_bbox: np.ndarray | None = None   # [x1, y1, x2, y2]
        self.target_area: float = 0.0                 # bbox area for fallback matching
        self.target_distance_m: float | None = None
        self.lost_timer = 0.0
        self.no_face_timer = 0.0
        self.last_target_switch_time = 0.0
        self.smoothed_attention_pt: np.ndarray | None = None

        # ---- Start processing loop ----
        self.timer = self.create_timer(timer_period, self._timer_callback)
        self.get_logger().info('Person tracking node started')

    def _resolve_inference_device(self, requested_device: str) -> str:
        """Validate requested inference device and fall back safely if needed."""
        if requested_device in ('', 'auto'):
            return ''

        if requested_device.lower() == 'cpu':
            return 'cpu'

        # Any non-CPU explicit request is treated as a CUDA device selection.
        if torch is None:
            self.get_logger().warn(
                "Device set to CUDA, but PyTorch is not importable. Falling back to CPU.")
            return 'cpu'

        if not torch.cuda.is_available() or torch.cuda.device_count() == 0:
            self.get_logger().warn(
                f"Device set to '{requested_device}', but CUDA is unavailable in this torch build "
                f"(torch={torch.__version__}). Falling back to CPU.")
            return 'cpu'

        return requested_device

    # ===================================================================
    #  Main Loop
    # ===================================================================
    def _timer_callback(self):
        self.get_logger().debug('Timer callback start')
        ret, frame = self.cap.read()
        if not ret:
            self.get_logger().warn('Failed to capture frame', throttle_duration_sec=5.0)
            return

        self.get_logger().debug('Frame captured')

        if self.use_worker:
            if self.inference_in_q.empty():
                self.inference_in_q.put(frame)

            detections = []
            try:
                while True:
                    detections = _deserialize_detections(self.inference_out_q.get_nowait())
            except Empty:
                pass
        else:
            # --- Run YOLOv8‐Pose inference ---
            inference_kwargs = dict(conf=self.conf_threshold, verbose=False)
            if self.device:
                inference_kwargs['device'] = self.device
            self.get_logger().debug('Starting inference')
            results = self.model(frame, **inference_kwargs)
            self.get_logger().debug('Inference complete')

            # --- Extract person detections ---
            detections = self._extract_person_detections(results)

        detections = self._prepare_detections(detections)

        # --- No detections path ---
        if len(detections) == 0:
            self._handle_no_detections(frame)
            return

        # --- State machine (each method returns the matched detection) ---
        matched_det = None
        if self.state == TrackingState.SEARCHING:
            matched_det = self._select_closest_person(detections)
        elif self.state == TrackingState.TRACKING:
            matched_det = self._update_tracking(detections)
        elif self.state == TrackingState.LOST:
            matched_det = self._handle_lost_state(detections)

        # --- Publish attention offset when tracking ---
        if self.state == TrackingState.TRACKING and matched_det is not None:
            self._publish_head_offset(matched_det, frame)
        else:
            # Not actively tracking — still publish inactive status
            active_msg = Bool()
            active_msg.data = False
            self.tracking_active_pub.publish(active_msg)

        # --- Always publish state ---
        self._publish_state()

        # --- Annotated image for debugging ---
        if self.publish_viz or self.show_window:
            self._publish_annotated_image(frame, detections)

    # ===================================================================
    #  Detection helpers
    # ===================================================================
    def _extract_person_detections(self, results) -> list[dict]:
        """Return a list of dicts with bbox, confidence, keypoints, area."""
        detections: list[dict] = []
        result = results[0]

        if result.boxes is None or len(result.boxes) == 0:
            return detections

        boxes = result.boxes.xyxy.cpu().numpy()
        confs = result.boxes.conf.cpu().numpy()
        classes = result.boxes.cls.cpu().numpy()
        keypoints = (result.keypoints.data.cpu().numpy()
                     if result.keypoints is not None else None)

        for i in range(len(boxes)):
            if int(classes[i]) != 0:          # only person class
                continue
            bbox = boxes[i]
            detections.append({
                'bbox': bbox,                 # [x1, y1, x2, y2]
                'confidence': float(confs[i]),
                'keypoints': keypoints[i] if keypoints is not None else None,
                'area': float((bbox[2] - bbox[0]) * (bbox[3] - bbox[1])),
            })

        return detections

    def _prepare_detections(self, detections: list[dict]) -> list[dict]:
        """Attach robust distance/head metrics and apply distance culling."""
        prepared: list[dict] = []
        for det in detections:
            distance_m = self._estimate_distance_m(det)
            if distance_m is None or distance_m > self.max_tracking_distance_m:
                continue

            track_bbox = self._compute_tracking_bbox(det)
            track_w = max(1.0, float(track_bbox[2] - track_bbox[0]))
            track_h = max(1.0, float(track_bbox[3] - track_bbox[1]))

            enriched = dict(det)
            enriched['distance_m'] = float(distance_m)
            enriched['tracking_bbox'] = track_bbox
            enriched['tracking_area'] = float(track_w * track_h)
            prepared.append(enriched)

        return prepared

    def _compute_tracking_bbox(self, detection: dict) -> np.ndarray:
        """Create a head/face-focused box used for lock tracking (not body box)."""
        bbox = detection['bbox']
        kps = detection['keypoints']

        if kps is not None:
            points = []
            for idx in [NOSE, LEFT_EYE, RIGHT_EYE, LEFT_EAR, RIGHT_EAR]:
                if kps[idx][2] > self.kp_conf_threshold:
                    points.append(kps[idx][:2])

            # Primary: visible face keypoints define a tight face tracking box.
            if len(points) >= 2:
                pts = np.asarray(points, dtype=np.float32)
                x1 = float(np.min(pts[:, 0]))
                y1 = float(np.min(pts[:, 1]))
                x2 = float(np.max(pts[:, 0]))
                y2 = float(np.max(pts[:, 1]))
                size = max(10.0, x2 - x1, y2 - y1)
                pad = 0.7 * size
                return np.array([x1 - pad, y1 - pad, x2 + pad, y2 + pad], dtype=np.float32)

            # Secondary: shoulders visible, estimate head region above shoulders.
            sh_pts = []
            for idx in [LEFT_SHOULDER, RIGHT_SHOULDER]:
                if kps[idx][2] > self.kp_conf_threshold:
                    sh_pts.append(kps[idx][:2])
            if sh_pts:
                sh = np.asarray(sh_pts, dtype=np.float32)
                cx = float(np.mean(sh[:, 0]))
                y_top = float(np.min(sh[:, 1]))
                body_h = max(20.0, float(bbox[3] - bbox[1]))
                head_h = 0.35 * body_h
                head_w = 0.28 * body_h
                return np.array([cx - head_w / 2.0,
                                 y_top - head_h,
                                 cx + head_w / 2.0,
                                 y_top], dtype=np.float32)

        # Fallback: top-center head proxy from body height only.
        # Using body width here makes lock/switch sensitive to arm spread.
        body_h = max(20.0, float(bbox[3] - bbox[1]))
        cx = float((bbox[0] + bbox[2]) / 2.0)
        cy_top = float(bbox[1])
        head_w = 0.26 * body_h
        head_h = 0.32 * body_h
        return np.array([cx - head_w / 2.0,
                         cy_top,
                         cx + head_w / 2.0,
                         cy_top + head_h], dtype=np.float32)

    def _camera_fx(self) -> float | None:
        if self.camera_fx_px > 0.0:
            return self.camera_fx_px

        fov_rad = np.deg2rad(self.camera_horizontal_fov_deg)
        if fov_rad <= 0.0 or fov_rad >= np.pi:
            return None
        return (self.frame_width / 2.0) / np.tan(fov_rad / 2.0)

    def _estimate_face_size_px(self, detection: dict) -> float | None:
        kps = detection['keypoints']
        if kps is None:
            return None

        candidates: list[float] = []
        if kps[LEFT_EYE][2] > self.kp_conf_threshold and kps[RIGHT_EYE][2] > self.kp_conf_threshold:
            candidates.append(float(np.linalg.norm(kps[LEFT_EYE][:2] - kps[RIGHT_EYE][:2])))
        if kps[LEFT_EAR][2] > self.kp_conf_threshold and kps[RIGHT_EAR][2] > self.kp_conf_threshold:
            candidates.append(float(np.linalg.norm(kps[LEFT_EAR][:2] - kps[RIGHT_EAR][:2])))

        candidates = [d for d in candidates if d > 1.0]
        return max(candidates) if candidates else None

    def _estimate_distance_m(self, detection: dict) -> float | None:
        """Estimate distance from face geometry first, then bbox fallback."""
        kps = detection['keypoints']
        fx = self._camera_fx()

        if kps is not None and fx is not None:
            if (kps[LEFT_EYE][2] > self.kp_conf_threshold
                    and kps[RIGHT_EYE][2] > self.kp_conf_threshold):
                eye_px = float(np.linalg.norm(kps[LEFT_EYE][:2] - kps[RIGHT_EYE][:2]))
                if eye_px > 1.0:
                    return (fx * self.interpupillary_distance_m) / eye_px

            if (kps[LEFT_EAR][2] > self.kp_conf_threshold
                    and kps[RIGHT_EAR][2] > self.kp_conf_threshold):
                ear_px = float(np.linalg.norm(kps[LEFT_EAR][:2] - kps[RIGHT_EAR][:2]))
                if ear_px > 1.0:
                    return (fx * self.ear_span_m) / ear_px

        return self._estimate_distance_m_from_bbox(detection['bbox'])

    def _set_target_from_detection(
            self,
            detection: dict,
            reset_attention: bool = False,
            switched: bool = False) -> None:
        """Update target state from one detection using head/face tracking box."""
        self.target_bbox = detection['tracking_bbox'].copy()
        self.target_area = detection['tracking_area']
        self.target_distance_m = detection.get('distance_m')
        if switched:
            self.last_target_switch_time = time.monotonic()
        if reset_attention:
            self.smoothed_attention_pt = None

    def _estimate_distance_m_from_bbox(self, bbox: np.ndarray) -> float | None:
        """Estimate person distance from bbox height using a pinhole model.

        Uses calibrated fy when available; otherwise falls back to vertical FOV.
        """
        bbox_height_px = float(bbox[3] - bbox[1])
        if bbox_height_px <= 1.0:
            return None

        focal_len_px = self.camera_fy_px
        if focal_len_px <= 0.0:
            if self.camera_vertical_fov_deg > 0.0:
                fov_rad = np.deg2rad(self.camera_vertical_fov_deg)
                if 0.0 < fov_rad < np.pi:
                    focal_len_px = (self.frame_height / 2.0) / np.tan(fov_rad / 2.0)

        if focal_len_px <= 0.0:
            fx = self._camera_fx()
            if fx is not None:
                focal_len_px = fx

        if focal_len_px <= 0.0 or self.approx_person_height_m <= 0.0:
            return None

        return (focal_len_px * self.approx_person_height_m) / bbox_height_px

    # ===================================================================
    #  State machine transitions
    # ===================================================================
    def _select_closest_person(self, detections: list[dict]) -> dict | None:
        """Pick closest person by head/face tracking area."""
        if not detections:
            return None
        best = max(detections, key=lambda d: d['tracking_area'])
        self._set_target_from_detection(best, reset_attention=True, switched=True)
        self.state = TrackingState.TRACKING
        self.lost_timer = 0.0
        self.get_logger().info(
            f'Target acquired – distance {best.get("distance_m", float("nan")):.2f}m')
        return best

    def _update_tracking(self, detections: list[dict]) -> dict | None:
        """Keep following the target via IoU matching with fallbacks.

        Improvements over pure IoU:
        1. Closest‐person switching — if someone is significantly closer
           (larger bbox), switch to them regardless of IoU.
        2. Single‐person fallback — if only one person is detected and IoU
           fails (likely due to camera motion), keep tracking them.
        3. Area‐based fallback — if IoU fails with multiple people, try
           matching by bounding‐box area similarity.
        """
        # --- IoU match ---
        match = self._find_matching_detection(detections)

        # --- Closest-person switching ---
        closest = max(detections, key=lambda d: d['tracking_area'])
        current_area = match['tracking_area'] if match is not None else self.target_area
        can_switch = (time.monotonic() - self.last_target_switch_time) >= self.target_switch_cooldown_sec
        if (current_area > 0
                and closest['tracking_area'] > current_area * self.closest_switch_ratio
                and can_switch
                and closest is not match):
            self.get_logger().info(
                f'Switching to closer person '
                f'(distance {closest.get("distance_m", float("nan")):.2f}m)',
                throttle_duration_sec=1.0)
            self._set_target_from_detection(closest, reset_attention=True, switched=True)
            self.lost_timer = 0.0
            return closest

        # --- IoU matched normally ---
        if match is not None:
            self._set_target_from_detection(match)
            self.lost_timer = 0.0
            return match

        # --- IoU failed: Fallback 1 — single person in frame ---
        if len(detections) == 1:
            det = detections[0]
            self._set_target_from_detection(det)
            self.lost_timer = 0.0
            return det

        # --- IoU failed: Fallback 2 — distance-based matching ---
        distance_match = self._find_distance_match(detections)
        if distance_match is not None:
            self._set_target_from_detection(distance_match)
            self.lost_timer = 0.0
            return distance_match

        # --- IoU failed: Fallback 3 — area-based matching ---
        area_match = self._find_area_match(detections)
        if area_match is not None:
            self._set_target_from_detection(area_match)
            self.lost_timer = 0.0
            return area_match

        # --- All matching failed → LOST ---
        self.state = TrackingState.LOST
        self.lost_timer = 0.0
        self.get_logger().info('Target lost – entering LOST state')
        return None

    def _handle_lost_state(self, detections: list[dict]) -> dict | None:
        """Grace period: try to re‐acquire the target before resetting."""
        dt = self.timer.timer_period_ns / 1e9
        self.lost_timer += dt

        # Try IoU match
        match = self._find_matching_detection(detections)
        if match is not None:
            self._set_target_from_detection(match, reset_attention=True)
            self.state = TrackingState.TRACKING
            self.lost_timer = 0.0
            self.get_logger().info('Target re‐acquired (IoU)')
            return match

        # Try single-person fallback
        if len(detections) == 1:
            det = detections[0]
            self._set_target_from_detection(det, reset_attention=True)
            self.state = TrackingState.TRACKING
            self.lost_timer = 0.0
            self.get_logger().info('Target re‐acquired (single person)')
            return det

        # Try distance-based matching
        distance_match = self._find_distance_match(detections)
        if distance_match is not None:
            self._set_target_from_detection(distance_match, reset_attention=True)
            self.state = TrackingState.TRACKING
            self.lost_timer = 0.0
            self.get_logger().info('Target re‐acquired (distance match)')
            return distance_match

        # Try area-based matching
        area_match = self._find_area_match(detections)
        if area_match is not None:
            self._set_target_from_detection(area_match, reset_attention=True)
            self.state = TrackingState.TRACKING
            self.lost_timer = 0.0
            self.get_logger().info('Target re‐acquired (area match)')
            return area_match

        # Timeout → go to SEARCHING and pick closest
        if self.lost_timer > self.lost_timeout:
            self.state = TrackingState.SEARCHING
            self.target_bbox = None
            self.target_area = 0.0
            self.target_distance_m = None
            self.smoothed_attention_pt = None
            self.get_logger().info('Lost timeout – back to SEARCHING')
            return self._select_closest_person(detections)

        return None

    def _handle_no_detections(self, frame):
        """No persons visible at all."""
        dt = self.timer.timer_period_ns / 1e9

        if self.state == TrackingState.TRACKING:
            self.state = TrackingState.LOST
            self.lost_timer = 0.0
            self.get_logger().info('Target lost – entering LOST state')
        elif self.state == TrackingState.LOST:
            self.lost_timer += dt

        self.no_face_timer = 0.0
        self.target_bbox = None
        self.target_area = 0.0
        self.target_distance_m = None
        self.smoothed_attention_pt = None

        scan_active = (
            self.state == TrackingState.LOST
            and self.lost_timer >= self.lost_scan_start_sec
            and self.lost_timer < (self.lost_scan_start_sec + self.lost_scan_max_duration_sec)
        )

        if (self.state == TrackingState.LOST
                and self.lost_timer >= (self.lost_scan_start_sec + self.lost_scan_max_duration_sec)):
            self.state = TrackingState.SEARCHING
            self.lost_timer = 0.0
            self.get_logger().info('LOST scan timed out – back to SEARCHING')

        if scan_active:
            self._publish_lost_scan_offset()
        else:
            active_msg = Bool()
            active_msg.data = False
            self.tracking_active_pub.publish(active_msg)

        face_msg = Bool()
        face_msg.data = False
        self.face_visible_pub.publish(face_msg)

        self._publish_state()

        if self.publish_viz or self.show_window:
            self._publish_annotated_image(frame, [])

    # ===================================================================
    #  IoU matching
    # ===================================================================
    def _find_matching_detection(self, detections: list[dict]) -> dict | None:
        """Return the detection with the highest IoU to self.target_bbox."""
        if self.target_bbox is None:
            return None

        best_iou = 0.0
        best_match = None

        for det in detections:
            iou = self._compute_iou(self.target_bbox, det['tracking_bbox'])
            if iou > best_iou:
                best_iou = iou
                best_match = det

        return best_match if best_iou >= self.iou_threshold else None

    @staticmethod
    def _compute_iou(box1: np.ndarray, box2: np.ndarray) -> float:
        """Compute Intersection‐over‐Union for two [x1, y1, x2, y2] boxes."""
        x1 = max(box1[0], box2[0])
        y1 = max(box1[1], box2[1])
        x2 = min(box1[2], box2[2])
        y2 = min(box1[3], box2[3])

        intersection = max(0, x2 - x1) * max(0, y2 - y1)
        area1 = (box1[2] - box1[0]) * (box1[3] - box1[1])
        area2 = (box2[2] - box2[0]) * (box2[3] - box2[1])
        union = area1 + area2 - intersection

        return float(intersection / union) if union > 0 else 0.0

    def _find_area_match(self, detections: list[dict]) -> dict | None:
        """Find the detection whose area is most similar to the current target.

        Used as a fallback when IoU matching fails (e.g. because of camera
        motion shifting all bounding boxes).
        """
        if self.target_area <= 0.0:
            return None

        lo = self.target_area * (1.0 - self.area_match_tolerance)
        hi = self.target_area * (1.0 + self.area_match_tolerance)

        best: dict | None = None
        best_diff = float('inf')

        for det in detections:
            det_area = det['tracking_area']
            if lo <= det_area <= hi:
                diff = abs(det_area - self.target_area)
                if diff < best_diff:
                    best_diff = diff
                    best = det

        return best

    def _find_distance_match(self, detections: list[dict]) -> dict | None:
        """Find detection with distance nearest to current target distance."""
        if self.target_distance_m is None:
            return None

        best: dict | None = None
        best_diff = float('inf')
        for det in detections:
            dist = det.get('distance_m')
            if dist is None:
                continue
            diff = abs(dist - self.target_distance_m)
            if diff <= self.distance_match_tolerance_m and diff < best_diff:
                best_diff = diff
                best = det

        return best

    @staticmethod
    def _has_face_keypoints(detection: dict, kp_conf: float) -> bool:
        """Return True if any core face keypoint (nose, eyes) is visible."""
        kps = detection['keypoints']
        if kps is None:
            return False
        for idx in [NOSE, LEFT_EYE, RIGHT_EYE]:
            if kps[idx][2] > kp_conf:
                return True
        return False

    # ===================================================================
    #  Attention‐point computation
    # ===================================================================
    def _get_attention_point(self, detection: dict) -> np.ndarray:
        """Determine where on the person's head/face to direct attention.

        Fallback chain:
            1. Midpoint between both eyes
            2. Nose
            3. Midpoint between both ears
            4. Any single visible face keypoint
            5a. If shoulders visible but no face → point ABOVE bbox top
                (face is likely above the frame → strong "look up" signal)
            5b. Otherwise → top‐centre of bounding box (10 % from top)
        """
        kps = detection['keypoints']

        if kps is not None:
            # 1) Midpoint between eyes
            left_eye, right_eye = kps[LEFT_EYE], kps[RIGHT_EYE]
            if (left_eye[2] > self.kp_conf_threshold
                    and right_eye[2] > self.kp_conf_threshold):
                return np.array([(left_eye[0] + right_eye[0]) / 2.0,
                                 (left_eye[1] + right_eye[1]) / 2.0])

            # 2) Nose
            nose = kps[NOSE]
            if nose[2] > self.kp_conf_threshold:
                return np.array([nose[0], nose[1]])

            # 3) Midpoint between ears
            left_ear, right_ear = kps[LEFT_EAR], kps[RIGHT_EAR]
            if (left_ear[2] > self.kp_conf_threshold
                    and right_ear[2] > self.kp_conf_threshold):
                return np.array([(left_ear[0] + right_ear[0]) / 2.0,
                                 (left_ear[1] + right_ear[1]) / 2.0])

            # 4) Any single visible face keypoint
            for idx in [NOSE, LEFT_EYE, RIGHT_EYE, LEFT_EAR, RIGHT_EAR]:
                if kps[idx][2] > self.kp_conf_threshold:
                    return np.array([kps[idx][0], kps[idx][1]])

        # 5) Fallback – face is not visible
        bbox = detection['bbox']
        cx = (bbox[0] + bbox[2]) / 2.0
        bbox_height = bbox[3] - bbox[1]

        # Check if shoulders are visible → body present but face out of frame
        if kps is not None:
            l_sh = kps[LEFT_SHOULDER]
            r_sh = kps[RIGHT_SHOULDER]
            has_shoulders = (l_sh[2] > self.kp_conf_threshold
                             or r_sh[2] > self.kp_conf_threshold)
            if has_shoulders:
                # Body visible, face likely ABOVE the frame → target above
                # the bbox top to generate a strong "look up" signal.
                # The offset normalisation will clip to -1.0 at most.
                return np.array([cx, bbox[1] - bbox_height * 0.2])

        # Generic fallback — top‐centre of bounding box
        return np.array([cx, bbox[1] + bbox_height * 0.10])

    def _apply_no_face_vertical_reacquire(
            self,
            detection: dict,
            attention_pt: np.ndarray) -> np.ndarray:
        """Add a small up/down sweep around expected face height when face is hidden."""
        if self.no_face_timer < self.face_reacquire_delay_sec:
            return attention_pt

        bbox = detection['bbox']
        bbox_height = max(1.0, float(bbox[3] - bbox[1]))
        expected_y = float(bbox[1] + bbox_height * self.face_reacquire_bbox_top_fraction)

        kps = detection['keypoints']
        if kps is not None:
            shoulder_ys = []
            for idx in [LEFT_SHOULDER, RIGHT_SHOULDER]:
                if kps[idx][2] > self.kp_conf_threshold:
                    shoulder_ys.append(float(kps[idx][1]))
            if shoulder_ys:
                expected_y = min(shoulder_ys) - bbox_height * self.face_reacquire_above_shoulder_fraction

        elapsed = self.no_face_timer - self.face_reacquire_delay_sec
        sweep_amp_px = max(2.0, bbox_height * self.face_reacquire_sweep_fraction)
        sweep_px = sweep_amp_px * np.sin(2.0 * np.pi * self.face_reacquire_sweep_hz * elapsed)

        return np.array([attention_pt[0], expected_y + sweep_px], dtype=np.float32)

    def _publish_lost_scan_offset(self):
        """Sweep horizontally while LOST for a prolonged period to re-find people."""
        elapsed = max(0.0, self.lost_timer - self.lost_scan_start_sec)
        x = self.lost_scan_x_amplitude * np.sin(2.0 * np.pi * self.lost_scan_frequency_hz * elapsed)

        point_msg = Point()
        point_msg.x = float(np.clip(x, -1.0, 1.0))
        point_msg.y = float(np.clip(self.lost_scan_y_offset, -1.0, 1.0))
        point_msg.z = 0.0
        self.head_offset_pub.publish(point_msg)

        active_msg = Bool()
        active_msg.data = True
        self.tracking_active_pub.publish(active_msg)

        self.get_logger().info(
            'LOST scan active: sweeping head horizontally',
            throttle_duration_sec=3.0)

    # ===================================================================
    #  Publishing
    # ===================================================================
    def _publish_head_offset(self, detection: dict, frame: np.ndarray):
        """Publish the normalised (x, y) offset of the attention point."""
        dt = self.timer.timer_period_ns / 1e9
        face_visible = self._has_face_keypoints(detection, self.kp_conf_threshold)
        if face_visible:
            self.no_face_timer = 0.0
        else:
            self.no_face_timer += dt

        attention_pt = self._get_attention_point(detection)
        if not face_visible:
            attention_pt = self._apply_no_face_vertical_reacquire(detection, attention_pt)

        alpha = float(np.clip(self.attention_smoothing_alpha, 0.0, 1.0))
        if self.smoothed_attention_pt is None or alpha >= 1.0:
            self.smoothed_attention_pt = attention_pt.astype(np.float32)
        else:
            self.smoothed_attention_pt = (
                (1.0 - alpha) * self.smoothed_attention_pt + alpha * attention_pt)

        attention_pt = self.smoothed_attention_pt

        h, w = frame.shape[:2]

        offset_x = (attention_pt[0] - w / 2.0) / (w / 2.0)
        offset_y = (attention_pt[1] - h / 2.0) / (h / 2.0)

        point_msg = Point()
        point_msg.x = float(np.clip(offset_x, -1.0, 1.0))
        point_msg.y = float(np.clip(offset_y, -1.0, 1.0))
        point_msg.z = float(detection['tracking_area'])
        self.head_offset_pub.publish(point_msg)

        active_msg = Bool()
        active_msg.data = True
        self.tracking_active_pub.publish(active_msg)

        # Publish whether face keypoints are visible
        face_msg = Bool()
        face_msg.data = face_visible
        self.face_visible_pub.publish(face_msg)

    def _publish_state(self):
        msg = String()
        msg.data = self.state.value
        self.tracking_state_pub.publish(msg)

    # ===================================================================
    #  Visualisation
    # ===================================================================
    def _publish_annotated_image(self, frame: np.ndarray,
                                  detections: list[dict]):
        """Draw bounding boxes, keypoints, and attention line on the frame."""
        vis = frame.copy()
        h, w = vis.shape[:2]

        # Centre crosshair
        cv2.line(vis, (w // 2 - 20, h // 2), (w // 2 + 20, h // 2),
                 (255, 255, 255), 1)
        cv2.line(vis, (w // 2, h // 2 - 20), (w // 2, h // 2 + 20),
                 (255, 255, 255), 1)

        target_vis_det = None
        if self.target_bbox is not None and detections:
            best_iou = 0.0
            for det in detections:
                iou = self._compute_iou(self.target_bbox, det['tracking_bbox'])
                if iou > best_iou:
                    best_iou = iou
                    target_vis_det = det
            if best_iou < self.iou_threshold:
                target_vis_det = None

        for det in detections:
            bbox = det['bbox'].astype(int)
            is_target = det is target_vis_det

            if is_target:
                color, thickness = (0, 255, 0), 3
                distance_m = det.get('distance_m')
                if distance_m is None:
                    distance_m = self._estimate_distance_m(det)
                if distance_m is None:
                    label = f'TARGET {det["confidence"]:.2f}  D:--'
                else:
                    label = (
                        f'TARGET {det["confidence"]:.2f}  '
                        f'D:{distance_m:.2f}m')

                # Attention point
                att = self._get_attention_point(det).astype(int)
                cv2.circle(vis, tuple(att), 8, (0, 0, 255), -1)
                cv2.circle(vis, tuple(att), 12, (0, 0, 255), 2)
                cv2.line(vis, (w // 2, h // 2), tuple(att), (0, 255, 255), 2)

                # Face keypoints & skeleton
                kps = det['keypoints']
                if kps is not None:
                    for idx in [NOSE, LEFT_EYE, RIGHT_EYE, LEFT_EAR, RIGHT_EAR]:
                        if kps[idx][2] > self.kp_conf_threshold:
                            pt = tuple(kps[idx][:2].astype(int))
                            cv2.circle(vis, pt, 4, (255, 0, 255), -1)
                    for (a, b) in SKELETON_PAIRS:
                        if (kps[a][2] > self.kp_conf_threshold
                                and kps[b][2] > self.kp_conf_threshold):
                            pt_a = tuple(kps[a][:2].astype(int))
                            pt_b = tuple(kps[b][:2].astype(int))
                            cv2.line(vis, pt_a, pt_b, (255, 0, 255), 1)
            else:
                color, thickness = (255, 0, 0), 1
                label = f'Person {det["confidence"]:.2f}'

            cv2.rectangle(vis, (bbox[0], bbox[1]), (bbox[2], bbox[3]),
                          color, thickness)
            cv2.putText(vis, label, (bbox[0], bbox[1] - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)

        # State indicator
        state_colors = {
            TrackingState.SEARCHING: (0, 165, 255),   # orange
            TrackingState.TRACKING:  (0, 255, 0),     # green
            TrackingState.LOST:      (0, 0, 255),     # red
        }
        cv2.putText(vis, f'State: {self.state.value}', (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8,
                    state_colors[self.state], 2)

        if self.publish_viz:
            img_msg = self.bridge.cv2_to_imgmsg(vis, encoding='bgr8')
            self.annotated_image_pub.publish(img_msg)

        if self.show_window:
            cv2.imshow('Person Tracking', vis)
            cv2.waitKey(1)

    # ===================================================================
    #  Cleanup
    # ===================================================================
    def destroy_node(self):
        if getattr(self, 'use_worker', False):
            try:
                self.inference_in_q.put_nowait(None)
            except Exception:
                pass
            if getattr(self, 'worker_process', None) is not None:
                self.worker_process.join(timeout=2.0)
                if self.worker_process.is_alive():
                    self.worker_process.terminate()
        if self.cap.isOpened():
            self.cap.release()
            self.get_logger().info('Camera released')
        if self.show_window:
            cv2.destroyAllWindows()
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = PersonTrackingNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
