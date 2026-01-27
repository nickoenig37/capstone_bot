# Stereo Depth Pipeline

End-to-end pipeline to train a two-view (left/right RGB) neural network to predict per-pixel depth using D435 depth supervision.

## Components
- `datasets/` : Dataset loaders (two-view RGB + registered depth, masking).
- `models/` : Stereo depth neural networks (baseline early-fusion UNet-style + optional correlation).
- `losses/` : Composite losses (masked L1, smoothness, scale-invariant RMSE).
- `utils/` : Helpers for metrics, visualization, I/O.
- `registration/` : Camera calibration + depth registration utilities.
- `scripts/` : Executable scripts for training, evaluation, inference.
- `configs/` : YAML config files specifying dataset paths, hyperparameters.

## Quick Start

```bash
python -m venv venv
source venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
# Train
python scripts/train.py --config configs/default.yaml
# Inference
python scripts/infer.py --model checkpoints/best.pth --dataset /path/to/registered_dataset_root --output pred.png
```

## Dataset Format (after registration)
```
DATASET_ROOT/
  000001/
    left.npy          # RGB uint8 HxWx3
    right.npy         # RGB uint8 HxWx3
    depth.npy         # float32 meters HxW (aligned to left camera)
    meta.json         # optional metadata
  000002/
    ...
```

If depth is uint16 (millimeters) convert to float32 meters. Invalid pixels should be 0.

## Calibration & Registration Overview
1. Capture chessboard images from left, right, D435 RGB.
2. Calibrate intrinsics for each camera.
3. Calibrate extrinsics (R,t) between D435 and left camera.
4. Back-project D435 depth → 3D points.
5. Transform to left camera frame using extrinsics.
6. Project to left image plane → aligned depth map.
7. Save aligned depth as `depth.npy` in each sample folder.

Scripts in `registration/` assist with steps 2–6.

## Loss Functions
- Masked L1: ignore invalid depth pixels (==0 or > max_range).
- Smoothness: encourages spatial smoothness while preserving edges.
- Optional Scale-Invariant Log RMSE: improves relative depth accuracy.

## Model Variants
- `StereoEarlyFusionUNet`: Concatenate left/right → encoder → decoder.
- `StereoCorrelationNet` (placeholder): Builds a cost volume from feature correlation (future work).

## Metrics
- MAE (m) on valid pixels.
- RMSE (m).
- δ thresholds (optional future): fraction of pixels where max(pred/gt, gt/pred) < 1.25^k.

## Roadmap
- [ ] Implement cost volume variant.
- [ ] Mixed precision training.
- [ ] TensorBoard or WandB logging.
- [ ] ONNX export for deployment.

## License
MIT (adjust if needed).
