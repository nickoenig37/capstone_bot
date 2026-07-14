# Stereo Depth Pipeline

This folder is a separate research pipeline for stereo depth learning. It is not part of the main robot runtime, but it follows the same general idea: use paired left/right RGB images and depth supervision to predict per-pixel depth.

## What Is In Here

- `datasets/`: dataset loaders for stereo RGB pairs and registered depth.
- `models/`: stereo depth models, including baseline early-fusion and optional correlation-based variants.
- `losses/`: masked L1, smoothness, and scale-invariant depth losses.
- `utils/`: metrics, visualization, and file I/O helpers.
- `registration/`: camera calibration and depth registration tools.
- `scripts/`: training, evaluation, and inference entry points.
- `configs/`: YAML files for dataset paths and hyperparameters.

## Quick Start

```bash
python -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python scripts/train.py --config configs/default.yaml
python scripts/infer.py --model checkpoints/best.pth --dataset /path/to/registered_dataset_root --output pred.png
```

## Expected Dataset Layout

```text
DATASET_ROOT/
  000001/
    left.npy
    right.npy
    depth.npy
    meta.json
  000002/
    ...
```

Conventions:

- `left.npy` and `right.npy` should be uint8 RGB arrays with shape `H x W x 3`.
- `depth.npy` should be float32 meters aligned to the left camera.
- Invalid pixels should be `0`.
- If your source depth is stored in millimeters, convert it before training.

## Calibration And Registration

The typical registration flow is:

1. Capture calibration images for the left camera, right camera, and D435 RGB camera.
2. Calibrate intrinsics for each camera.
3. Estimate the extrinsics between the D435 and the left camera.
4. Back-project the D435 depth map into 3D.
5. Transform the 3D points into the left camera frame.
6. Reproject into the left image plane to create an aligned depth map.
7. Save the aligned depth as `depth.npy` in each sample directory.

## Model And Loss Notes

- Masked L1 ignores invalid depth pixels.
- Smoothness loss encourages locally consistent depth predictions.
- Scale-invariant terms help when the absolute depth scale is harder to recover.

## Current Scope

This folder is best understood as an experimental training pipeline. If you are extending it, keep the data format and registration assumptions explicit in the code and in the corresponding config files.
