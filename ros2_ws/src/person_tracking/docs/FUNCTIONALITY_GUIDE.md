# Person Tracking Functionality Guide

This guide explains every major behavior in the `person_tracking` package in simple terms.

## 1) What this package does

The node watches the camera feed, detects people, picks one person to follow, and publishes where the robot head should move.

It is designed to work with the `head_control` package by publishing:
- `~/head_offset` (`geometry_msgs/Point`)
- `~/tracking_active` (`std_msgs/Bool`)
- `~/face_visible` (`std_msgs/Bool`)
- `~/state` (`std_msgs/String`)
- `~/annotated_image` (`sensor_msgs/Image`, optional debug)

## 2) Detection pipeline

For each frame:
1. Run YOLOv8 pose model.
2. Keep only person class detections.
3. Estimate distance from bounding-box height.
4. Drop detections farther than `max_tracking_distance_m` (default 2.0 m).

Distance estimate uses:
- Calibrated `camera_fy_px` when provided.
- Vertical FOV fallback if `camera_fy_px <= 0`.

Approximation:
- `distance ~= (focal_length_pixels * person_height_m) / bbox_height_pixels`

## 3) Target selection and lock behavior

When multiple people are visible:
- Closest person is approximated as largest bounding box area.
- Tracking stays locked to current target using IoU matching.
- Target switches only when another person is significantly closer based on:
  - `closest_switch_ratio` (currently 1.50 in your config = 50% larger area required).

## 4) State machine

States:
- `searching`: no target locked yet.
- `tracking`: actively following one person.
- `lost`: target was lost; trying to reacquire.

Transitions (high level):
- `searching -> tracking`: pick closest visible person.
- `tracking -> lost`: target can no longer be matched.
- `lost -> tracking`: target reacquired.

## 5) LOST scan behavior (new)

If the robot remains in `lost` with no detections:
- It starts scanning after `lost_scan_start_sec` (default 20 s).
- Scan is a horizontal left-right sweep:
  - `lost_scan_x_amplitude`
  - `lost_scan_frequency_hz`
  - optional vertical bias `lost_scan_y_offset`
- During scan, `head_control` treats this as scan mode and recenters pitch toward 0,
  keeping the sweep mostly on the horizontal plane.

Purpose:
- Move camera viewpoint to re-find people instead of waiting stationary.

## 6) Hidden-face reacquisition behavior (new)

While tracking a person, if face landmarks are missing:
- The node estimates where face landmarks should be (based on shoulders/bbox top).
- It applies a small up/down sweep around that expected face height.
- Sweep starts after `face_reacquire_delay_sec`.

This helps recover face keypoints when the face is near frame edges or briefly occluded.

## 7) Attention point logic

When tracking, aim point priority is:
1. midpoint between eyes
2. nose
3. midpoint between ears
4. any visible face keypoint
5. fallback estimate near top of body bbox

If shoulders are visible but face is not, estimate face above shoulders.

## 8) Performance notes

CPU/GPU cost of new logic is very small compared to model inference:
- Mostly scalar arithmetic per detection.
- No extra neural inference.

Main performance wins still come from:
- 2 m distance culling (fewer boxes processed/drawn).
- disabling annotated image publishing in production.

## 9) Most important parameters to tune

Detection and filtering:
- `confidence_threshold`
- `max_tracking_distance_m`
- `camera_fy_px`
- `approx_person_height_m`

Tracking stability:
- `iou_threshold`
- `closest_switch_ratio`
- `area_match_tolerance`

LOST scan:
- `lost_scan_start_sec`
- `lost_scan_x_amplitude`
- `lost_scan_frequency_hz`

Face reacquisition:
- `face_reacquire_delay_sec`
- `face_reacquire_sweep_hz`
- `face_reacquire_sweep_fraction`

## 10) Quick verification checklist

1. Confirm state topic transitions:
   - `ros2 topic echo /person_tracking_node/state`
2. Confirm scan starts after 20 s in lost state.
3. Confirm face reacquisition sweep engages when body is visible but face keypoints disappear.
4. Confirm `closest_switch_ratio` remains `1.50` (50% handoff threshold).
