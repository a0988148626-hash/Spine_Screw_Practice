import json
from pathlib import Path

import nibabel as nib
import numpy as np

from src.io_utils import load_pair
from src.segment import seed_from_mask, segment_bone_component, params_for_label
from src.plan import plan_screw, neighbor_tangent_direction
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


def run_case_all_labels(ct_path, seg_path, out_dir=None, save_outputs=True):
    """對單一案例的「所有」椎體標籤一起執行分割、規劃與評估（CT／標註只載入一次）。

    v6：方向估計改用 tools/evaluate_spine_trajectory.py 驗證過的「整條脊柱走向」
    （同案例內前一個、後一個椎體的質心連線，見 src/plan.py 的
    neighbor_tangent_direction），取代 run_case() 單一椎體的 PCA 主軸選擇——後者
    在三個主軸跟 Z 軸夾角本來就接近（近似平手）的椎體上天生不穩定，預測遮罩的
    形狀誤差足以讓「選哪一軸」翻到方向真的不同的另一軸，在真實資料上量到方向
    誤差整體中位數從 17.6° 降到 1.9°（頸椎從 23.5° 降到 5.1°，完整對照見
    outputs/spine_trajectory/ 與 README「整條脊柱走向取代單一椎體 PCA」一節）。

    但「鄰近質心連線」需要前後都有鄰居；每個案例裡最上面、最下面那節（只有
    單側鄰居）維持用 run_case() 原本的 PCA 方法——這類邊界椎體用脊柱走向法時，
    平均雖然也進步，但出現過個別大幅變差的案例（尤其案例最上面那節，很可能
    是 C1，形狀跟一般椎體差很多），兩種方法在這類案例上互有優劣、沒有一致贏家，
    保守起見不換。案例內可用椎體少於 2 個時，沒有鄰居可用，全部退回 PCA。

    回傳結果清單，每個標籤一筆，欄位跟 run_case() 相同（供 batch_run.py 沿用
    既有 CSV／JSON 輸出邏輯）；單一標籤分割失敗時跳過該標籤，不影響同案例其他
    標籤（跟 run_case() 分開呼叫、個別失敗互不影響的行為一致）。
    """
    ct, seg, affine, spacing = load_pair(ct_path, seg_path)
    stem = Path(ct_path).stem.replace("_ct", "").replace(".nii", "")
    voxel_volume_mm3 = float(np.prod(spacing))
    labels = sorted(int(v) for v in np.unique(seg) if v != 0)

    entries = []  # 依標籤遞增（＝由上往下）排序，每個案例唯一的解剖順序
    for label in labels:
        gt_mask = seg == label
        if not gt_mask.any():
            continue
        try:
            seed = seed_from_mask(gt_mask)
            pred_mask = segment_bone_component(ct, seed, spacing=spacing, **params_for_label(label))
        except ValueError:
            continue
        plan_gt = plan_screw(gt_mask, affine)
        plan_pred = plan_screw(pred_mask, affine)
        entries.append({
            "label": label, "seed": seed, "gt_mask": gt_mask, "pred_mask": pred_mask,
            "plan_gt": plan_gt, "plan_pred": plan_pred,
        })

    n = len(entries)
    gt_centroids = [e["plan_gt"]["centroid"] for e in entries]
    pred_centroids = [e["plan_pred"]["centroid"] for e in entries]

    results = []
    for i, e in enumerate(entries):
        if n >= 2 and 0 < i < n - 1:
            gt_direction = neighbor_tangent_direction(gt_centroids, i)
            pred_direction = neighbor_tangent_direction(pred_centroids, i)
        else:
            gt_direction = e["plan_gt"]["direction"]
            pred_direction = e["plan_pred"]["direction"]

        label = e["label"]
        gt_mask, pred_mask = e["gt_mask"], e["pred_mask"]
        plan_gt, plan_pred = e["plan_gt"], e["plan_pred"]

        result = {
            "case": stem,
            "label": label,
            "seed_voxel": list(e["seed"]),
            "dice": round(dice(pred_mask, gt_mask), 4),
            "hd95_mm": round(hd95(pred_mask, gt_mask, spacing), 2),
            "entry_error_mm": round(float(np.linalg.norm(plan_pred["entry"] - plan_gt["entry"])), 2),
            "direction_error_deg": round(angle_deg(pred_direction, gt_direction), 2),
            "gt_entry_mm": [round(float(x), 2) for x in plan_gt["entry"]],
            "pred_entry_mm": [round(float(x), 2) for x in plan_pred["entry"]],
            "gt_volume_mm3": round(float(gt_mask.sum()) * voxel_volume_mm3, 2),
            "pred_volume_mm3": round(float(pred_mask.sum()) * voxel_volume_mm3, 2),
        }
        results.append(result)

        if save_outputs and out_dir is not None:
            out_path = Path(out_dir)
            out_path.mkdir(parents=True, exist_ok=True)
            (out_path / f"{stem}_label{label}_result.json").write_text(
                json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8"
            )
            pred_img = nib.Nifti1Image(pred_mask.astype(np.uint8), affine)
            nib.save(pred_img, str(out_path / f"{stem}_label{label}_pred.nii.gz"))

    return results
