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
import cv2
import numpy as np
from ultralytics import YOLO
from enum import Enum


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
        self.device = self.get_parameter('device').value

        # ---- Load YOLO model ----
        self.get_logger().info(f'Loading YOLOv8 Pose model: {model_path}')
        self.model = YOLO(model_path)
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

        # ---- Tracking state ----
        self.state = TrackingState.SEARCHING
        self.target_bbox: np.ndarray | None = None   # [x1, y1, x2, y2]
        self.lost_timer = 0.0

        # ---- Start processing loop ----
        self.timer = self.create_timer(timer_period, self._timer_callback)
        self.get_logger().info('Person tracking node started')

    # ===================================================================
    #  Main Loop
    # ===================================================================
    def _timer_callback(self):
        ret, frame = self.cap.read()
        if not ret:
            self.get_logger().warn('Failed to capture frame', throttle_duration_sec=5.0)
            return

        # --- Run YOLOv8‐Pose inference ---
        inference_kwargs = dict(conf=self.conf_threshold, verbose=False)
        if self.device:
            inference_kwargs['device'] = self.device
        results = self.model(frame, **inference_kwargs)

        # --- Extract person detections ---
        detections = self._extract_person_detections(results)

        # --- No detections path ---
        if len(detections) == 0:
            self._handle_no_detections(frame)
            return

        # --- State machine ---
        if self.state == TrackingState.SEARCHING:
            self._select_closest_person(detections)
        elif self.state == TrackingState.TRACKING:
            self._update_tracking(detections)
        elif self.state == TrackingState.LOST:
            self._handle_lost_state(detections)

        # --- Publish attention offset when tracking ---
        if self.state == TrackingState.TRACKING and self.target_bbox is not None:
            target_det = self._find_matching_detection(detections)
            if target_det is not None:
                self._publish_head_offset(target_det, frame)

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

    # ===================================================================
    #  State machine transitions
    # ===================================================================
    def _select_closest_person(self, detections: list[dict]):
        """Pick the person with the largest bounding‐box area (closest)."""
        if not detections:
            return
        largest = max(detections, key=lambda d: d['area'])
        self.target_bbox = largest['bbox'].copy()
        self.state = TrackingState.TRACKING
        self.lost_timer = 0.0
        self.get_logger().info(
            f'Target acquired – bbox area {largest["area"]:.0f}')

    def _update_tracking(self, detections: list[dict]):
        """Keep following the target via IoU matching."""
        match = self._find_matching_detection(detections)
        if match is not None:
            self.target_bbox = match['bbox'].copy()
            self.lost_timer = 0.0
        else:
            self.state = TrackingState.LOST
            self.lost_timer = 0.0
            self.get_logger().info('Target lost – entering LOST state')

    def _handle_lost_state(self, detections: list[dict]):
        """Grace period: try to re‐acquire the target before resetting."""
        dt = self.timer.timer_period_ns / 1e9
        self.lost_timer += dt

        match = self._find_matching_detection(detections)
        if match is not None:
            self.target_bbox = match['bbox'].copy()
            self.state = TrackingState.TRACKING
            self.lost_timer = 0.0
            self.get_logger().info('Target re‐acquired')
            return

        if self.lost_timer > self.lost_timeout:
            self.state = TrackingState.SEARCHING
            self.target_bbox = None
            self.get_logger().info('Lost timeout – back to SEARCHING')
            self._select_closest_person(detections)

    def _handle_no_detections(self, frame):
        """No persons visible at all."""
        if self.state == TrackingState.TRACKING:
            self.state = TrackingState.LOST
            self.lost_timer = 0.0
        elif self.state == TrackingState.LOST:
            dt = self.timer.timer_period_ns / 1e9
            self.lost_timer += dt
            if self.lost_timer > self.lost_timeout:
                self.state = TrackingState.SEARCHING
                self.target_bbox = None

        # Publish inactive tracking
        active_msg = Bool()
        active_msg.data = False
        self.tracking_active_pub.publish(active_msg)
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
            iou = self._compute_iou(self.target_bbox, det['bbox'])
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
            5. Top‐center of bounding box (15 % down from top edge)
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

        # 5) Fallback – top‐center of bounding box
        bbox = detection['bbox']
        return np.array([(bbox[0] + bbox[2]) / 2.0,
                         bbox[1] + (bbox[3] - bbox[1]) * 0.15])

    # ===================================================================
    #  Publishing
    # ===================================================================
    def _publish_head_offset(self, detection: dict, frame: np.ndarray):
        """Publish the normalised (x, y) offset of the attention point."""
        attention_pt = self._get_attention_point(detection)
        h, w = frame.shape[:2]

        offset_x = (attention_pt[0] - w / 2.0) / (w / 2.0)
        offset_y = (attention_pt[1] - h / 2.0) / (h / 2.0)

        point_msg = Point()
        point_msg.x = float(np.clip(offset_x, -1.0, 1.0))
        point_msg.y = float(np.clip(offset_y, -1.0, 1.0))
        point_msg.z = float(detection['area'])
        self.head_offset_pub.publish(point_msg)

        active_msg = Bool()
        active_msg.data = True
        self.tracking_active_pub.publish(active_msg)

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

        for det in detections:
            bbox = det['bbox'].astype(int)
            is_target = (self.target_bbox is not None
                         and self._compute_iou(self.target_bbox,
                                               det['bbox']) > self.iou_threshold)

            if is_target:
                color, thickness = (0, 255, 0), 3
                label = f'TARGET {det["confidence"]:.2f}  A:{det["area"]:.0f}'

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
