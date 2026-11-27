import json
from pathlib import Path

import nibabel as nib
import numpy as np

from src.io_utils import load_pair
from src.segment import seed_from_mask, segment_bone_component, params_for_label
from src.plan import plan_screw
from src.metrics import dice, hd95, angle_deg


def run_case(ct_path, seg_path, label, out_dir=None, save_outputs=True):
    """對單一案例、單一椎體標籤執行分割、規劃與評估，回傳結果字典。

    由 run_pipeline.py（單案例 CLI）與 batch_run.py（多案例批次）共用。
    save_outputs=True 且給定 out_dir 時，會寫出結果 JSON 與預測遮罩 NIfTI。
    """
    ct, seg, affine, spacing = load_pair(ct_path, seg_path)

    gt_mask = seg == label
    if not gt_mask.any():
        raise ValueError(f"標註中找不到標籤 {label}，請確認 VerSe 的標籤編號")

    seed = seed_from_mask(gt_mask)
    pred_mask = segment_bone_component(ct, seed, spacing=spacing, **params_for_label(label))

    plan_gt = plan_screw(gt_mask, affine)
    plan_pred = plan_screw(pred_mask, affine)

    stem = Path(ct_path).stem.replace("_ct", "").replace(".nii", "")
    voxel_volume_mm3 = float(np.prod(spacing))

    result = {
        "case": stem,
        "label": label,
        "seed_voxel": list(seed),
        "dice": round(dice(pred_mask, gt_mask), 4),
        "hd95_mm": round(hd95(pred_mask, gt_mask, spacing), 2),
        "entry_error_mm": round(float(np.linalg.norm(plan_pred["entry"] - plan_gt["entry"])), 2),
        "direction_error_deg": round(angle_deg(plan_pred["direction"], plan_gt["direction"]), 2),
        "gt_entry_mm": [round(float(x), 2) for x in plan_gt["entry"]],
        "pred_entry_mm": [round(float(x), 2) for x in plan_pred["entry"]],
        "gt_volume_mm3": round(float(gt_mask.sum()) * voxel_volume_mm3, 2),
        "pred_volume_mm3": round(float(pred_mask.sum()) * voxel_volume_mm3, 2),
    }

    if save_outputs and out_dir is not None:
        out_dir = Path(out_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / f"{stem}_label{label}_result.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        pred_img = nib.Nifti1Image(pred_mask.astype(np.uint8), affine)
        nib.save(pred_img, str(out_dir / f"{stem}_label{label}_pred.nii.gz"))

    return result
