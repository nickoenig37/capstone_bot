#!/usr/bin/env python3
"""Standalone GPU inference worker for person tracking.

This module intentionally avoids ROS imports so the TensorRT / Ultralytics
runtime stays isolated from rclpy and the ROS executor.
"""

import ctypes
import glob
import os

import cv2
import numpy as np

try:
    import torch
    from torch.library import Library
except Exception:  # pragma: no cover - import failure handled at runtime
    torch = None
    Library = None


def _preload_nvidia_user_cuda_libs() -> None:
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

    current = os.environ.get('LD_LIBRARY_PATH', '')
    merged = ':'.join([p for p in [current, *lib_paths] if p])
    os.environ['LD_LIBRARY_PATH'] = merged

    for lib_dir in lib_paths:
        for so_path in sorted(glob.glob(os.path.join(lib_dir, '*.so*'))):
            try:
                ctypes.CDLL(so_path, mode=ctypes.RTLD_GLOBAL)
            except OSError:
                pass


def _install_torchvision_nms_shim() -> None:
    try:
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


def _serialize_detections(detections: list[dict]) -> list[dict]:
    serializable = []
    for det in detections:
        serializable.append({
            'bbox': det['bbox'].tolist() if isinstance(det['bbox'], np.ndarray) else det['bbox'],
            'confidence': float(det['confidence']),
            'keypoints': det['keypoints'].tolist() if isinstance(det['keypoints'], np.ndarray) else det['keypoints'],
            'area': float(det['area']),
            'distance_m': None if det.get('distance_m') is None else float(det['distance_m']),
        })
    return serializable


def _extract_person_detections(
    results,
    frame_height: int,
    max_tracking_distance_m: float,
    camera_fy_px: float,
    camera_vertical_fov_deg: float,
    approx_person_height_m: float) -> list[dict]:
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
        if int(classes[i]) != 0:
            continue
        bbox = boxes[i]
        detections.append({
            'bbox': bbox,
            'confidence': float(confs[i]),
            'keypoints': keypoints[i] if keypoints is not None else None,
            'area': float((bbox[2] - bbox[0]) * (bbox[3] - bbox[1])),
        })

    return detections


def worker_main(
    input_queue,
    output_queue,
    model_path,
    conf_threshold,
    device,
    frame_height=480,
    max_tracking_distance_m=2.0,
    camera_fy_px=0.0,
    camera_vertical_fov_deg=49.5,
    approx_person_height_m=1.7):
    """Run YOLO inference in a separate process and return serializable detections."""
    _preload_nvidia_user_cuda_libs()
    if torch is not None and Library is not None:
        try:
            lib = Library('torchvision', 'DEF')
            lib.define('nms(Tensor dets, Tensor scores, float iou_threshold) -> Tensor')
        except Exception:
            pass
    _install_torchvision_nms_shim()

    from ultralytics import YOLO

    model = YOLO(model_path, task='pose')

    while True:
        frame = input_queue.get()
        if frame is None:
            break

        inference_kwargs = dict(conf=conf_threshold, verbose=False)
        if device:
            inference_kwargs['device'] = device

        results = model(frame, **inference_kwargs)
        detections = _extract_person_detections(
            results,
            frame_height=frame_height,
            max_tracking_distance_m=max_tracking_distance_m,
            camera_fy_px=camera_fy_px,
            camera_vertical_fov_deg=camera_vertical_fov_deg,
            approx_person_height_m=approx_person_height_m)

        try:
            while output_queue.full():
                output_queue.get_nowait()
        except Exception:
            pass
        output_queue.put(_serialize_detections(detections))
