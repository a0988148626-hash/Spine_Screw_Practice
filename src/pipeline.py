import json
import subprocess
import tempfile
from pathlib import Path

import nibabel as nib
import numpy as np

from src.io_utils import load_pair
from src.segment import seed_from_mask, segment_bone_component, params_for_label
from src.plan import plan_screw, neighbor_tangent_direction
from src.metrics import dice, hd95, angle_deg
from src.totalsegmentator_backend import run_totalsegmentator, load_totalsegmentator_masks


def run_case(ct_path, seg_path, label, out_dir=None, save_outputs=True, backend="totalsegmentator"):
    """對單一案例、單一椎體標籤執行分割、規劃與評估，回傳結果字典。

    由 run_pipeline.py（單案例 CLI）與（歷史上）batch_run.py 共用；batch_run.py 現在
    改叫 run_case_all_labels()。`backend` 跟 run_case_all_labels() 同一套選項
    （預設 "totalsegmentator"，v8；"own" 切回 v1-v6 的 HU+橢球近似），只影響分割，
    不影響方向估計——這裡維持單一椎體自己的 PCA（跟 run_case_all_labels() 用整條
    脊柱走向不同），因為單案例 CLI 沒有「整個案例」的鄰居可用，保留原本的簡單行為。

    save_outputs=True 且給定 out_dir 時，會寫出結果 JSON 與預測遮罩 NIfTI。
    """
    if backend not in ("totalsegmentator", "own"):
        raise ValueError(f"未知的 backend：{backend}（只接受 'totalsegmentator' 或 'own'）")

    ct, seg, affine, spacing = load_pair(ct_path, seg_path)

    gt_mask = seg == label
    if not gt_mask.any():
        raise ValueError(f"標註中找不到標籤 {label}，請確認 VerSe 的標籤編號")

    seed = None
    pred_mask = None
    if backend == "totalsegmentator":
        ts_masks = _totalsegmentator_masks_for_case(ct_path, seg.shape)
        pred_mask = ts_masks.get(label)
    if pred_mask is None:
        seed = seed_from_mask(gt_mask)
        pred_mask = segment_bone_component(ct, seed, spacing=spacing, **params_for_label(label))

    plan_gt = plan_screw(gt_mask, affine)
    plan_pred = plan_screw(pred_mask, affine)

    stem = Path(ct_path).stem.replace("_ct", "").replace(".nii", "")
    voxel_volume_mm3 = float(np.prod(spacing))

    result = {
        "case": stem,
        "label": label,
        "seed_voxel": list(seed) if seed is not None else None,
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


def _totalsegmentator_masks_for_case(ct_path, expected_shape):
    """對這個案例跑一次 TotalSegmentator，回傳 {verse_label: pred_mask}（RAS
    canonical，跟 expected_shape 對齊）。失敗（TotalSegmentator 本身出錯、或
    輸出形狀跟標註不一致）時回傳空字典，呼叫端會讓每個標籤各自退回 own 方法，
    不是讓整個案例失敗。"""
    with tempfile.TemporaryDirectory() as tmp:
        out_nifti = Path(tmp) / "ts_total.nii.gz"
        try:
            run_totalsegmentator(ct_path, out_nifti)
        except subprocess.CalledProcessError:
            return {}
        return load_totalsegmentator_masks(out_nifti, expected_shape)


def run_case_all_labels(ct_path, seg_path, out_dir=None, save_outputs=True, backend="totalsegmentator"):
    """對單一案例的「所有」椎體標籤一起執行分割、規劃與評估（CT／標註只載入一次）。

    v8：分割 backbone 預設改用 TotalSegmentator（`backend="totalsegmentator"`），
    取代 v1-v6 一直使用的 HU+橢球近似（`backend="own"`，src/segment.py）。
    tools/evaluate_totalsegmentator_planning.py 的對照實驗證實這是目前最高槓桿的
    單一改動：整體 dice 0.560→0.833、進針點誤差 17.1→6.7mm、方向誤差 6.8°→1.5°
    （完整數字見 README「用 TotalSegmentator 驗證『換掉分割方法』的改善空間」）。
    TotalSegmentator 沒有對應類別的標籤（VerSe 25=L6 等）、或這個案例 TotalSegmentator
    本身執行失敗時，該標籤（或整個案例）自動退回 `own` 方法，不會整批失敗。

    這是一個誠實的取捨：換上外部預訓練模型，不再是純 numpy/scipy 自己寫的教學
    管線，多了 torch／totalsegmentator 依賴（約 2GB）、第一次執行需要網路下載模型
    權重、沒有 GPU 的機器上一個案例約 20-30 秒。想要原本從零自己寫的版本，
    `batch_run.py` 傳 `--backend own` 切回去。`run_case()`／`run_pipeline.py`
    （單案例 CLI）維持不變，仍是原本的 `own` 方法。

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
    if backend not in ("totalsegmentator", "own"):
        raise ValueError(f"未知的 backend：{backend}（只接受 'totalsegmentator' 或 'own'）")

    ct, seg, affine, spacing = load_pair(ct_path, seg_path)
    stem = Path(ct_path).stem.replace("_ct", "").replace(".nii", "")
    voxel_volume_mm3 = float(np.prod(spacing))
    labels = sorted(int(v) for v in np.unique(seg) if v != 0)

    ts_masks = {}
    if backend == "totalsegmentator":
        ts_masks = _totalsegmentator_masks_for_case(ct_path, seg.shape)

    entries = []  # 依標籤遞增（＝由上往下）排序，每個案例唯一的解剖順序
    for label in labels:
        gt_mask = seg == label
        if not gt_mask.any():
            continue
        seed = None  # TotalSegmentator 不用種子點；種子點只有 own 方法才有意義
        if label in ts_masks:
            pred_mask = ts_masks[label]
        else:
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
            "seed_voxel": list(e["seed"]) if e["seed"] is not None else None,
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
