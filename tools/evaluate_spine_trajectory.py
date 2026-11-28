"""
實驗性比較：用「整條脊柱走向」（同案例內前後椎體質心連線）取代單一椎體 PCA
估計方向，是否能改善 plan_screw 現有方向角度誤差，尤其是頸胸交界處那種
PCA 三軸 Z 分量近似平手、容易選錯軸的案例（見 README「頸椎專用參數校準」
限制 2，sub-verse242 的 C6／C7）。

只比較方向誤差，不算 hd95（在大體積 CT 上單筆要價數秒，是已知效能瓶頸，
跟方向估計本身無關，這裡不需要）。

方法：
    1. 每個案例只載入一次 CT／標註，對案例內所有出現的標籤都做分割＋plan_screw，
       取得每個標籤的 GT／預測質心與現有 PCA 方向。
    2. 把同一案例的質心依標籤遞增（＝由上往下）排序，用 neighbor_tangent_direction
       算出「整條脊柱走向」方向，GT 質心算 GT 側，預測質心算預測側。
    3. 對照兩種方向誤差：現有 PCA 版（兩側都用 plan_screw 的 PCA 方向）、
       新脊柱走向版（兩側都用 neighbor_tangent_direction）。

用法：
    python tools/evaluate_spine_trajectory.py --data-dir data/verse --out outputs/spine_trajectory
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from src.io_utils import load_pair
from src.segment import seed_from_mask, segment_bone_component, params_for_label
from src.plan import plan_screw, neighbor_tangent_direction
from src.metrics import angle_deg
from batch_run import find_cases


def process_case(ct_path, seg_path, case_id):
    ct, seg, affine, spacing = load_pair(str(ct_path), str(seg_path))
    labels = sorted(int(v) for v in np.unique(seg) if v != 0)

    per_label = []
    for label in labels:
        gt_mask = seg == label
        if not gt_mask.any():
            continue
        try:
            seed = seed_from_mask(gt_mask)
            pred_mask = segment_bone_component(ct, seed, spacing=spacing, **params_for_label(label))
            plan_gt = plan_screw(gt_mask, affine)
            plan_pred = plan_screw(pred_mask, affine)
        except ValueError as exc:
            print(f"[跳過] {case_id} label={label}：{exc}")
            continue
        per_label.append({
            "label": label,
            "gt_centroid": plan_gt["centroid"],
            "pred_centroid": plan_pred["centroid"],
            "gt_pca_dir": plan_gt["direction"],
            "pred_pca_dir": plan_pred["direction"],
        })

    if len(per_label) < 2:
        return []

    gt_centroids = [row["gt_centroid"] for row in per_label]
    pred_centroids = [row["pred_centroid"] for row in per_label]

    rows = []
    for i, row in enumerate(per_label):
        gt_tangent = neighbor_tangent_direction(gt_centroids, i)
        pred_tangent = neighbor_tangent_direction(pred_centroids, i)
        rows.append({
            "case": case_id,
            "label": row["label"],
            "pca_direction_error_deg": round(angle_deg(row["pred_pca_dir"], row["gt_pca_dir"]), 2),
            "tangent_direction_error_deg": round(angle_deg(pred_tangent, gt_tangent), 2),
        })
    return rows


def summarize(rows, key):
    values = np.array([row[key] for row in rows], dtype=float)
    return {
        "n": int(values.size),
        "mean": round(float(values.mean()), 3),
        "median": round(float(np.median(values)), 3),
        "std": round(float(values.std(ddof=1)), 3),
        "max": round(float(values.max()), 3),
    }


def main():
    parser = argparse.ArgumentParser(description="比較 PCA 方向估計 vs 整條脊柱走向方向估計")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--out", default="outputs/spine_trajectory")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    cases = find_cases(data_dir)
    print(f"共 {len(cases)} 個案例")

    all_rows = []
    for i, (ct_path, seg_path, case_id) in enumerate(cases):
        rows = process_case(ct_path, seg_path, case_id)
        all_rows.extend(rows)
        print(f"[{i+1}/{len(cases)}] {case_id}：{len(rows)} 筆")

    csv_path = out_dir / "trajectory_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=["case", "label", "pca_direction_error_deg", "tangent_direction_error_deg"])
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"\n已輸出：{csv_path}")

    summary = {
        "n": len(all_rows),
        "pca": summarize(all_rows, "pca_direction_error_deg"),
        "tangent": summarize(all_rows, "tangent_direction_error_deg"),
    }
    print("\n===== 整體比較 =====")
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    cervical_rows = [r for r in all_rows if 1 <= r["label"] <= 7]
    if cervical_rows:
        print("\n===== 頸椎（label 1-7）比較 =====")
        print(json.dumps({
            "n": len(cervical_rows),
            "pca": summarize(cervical_rows, "pca_direction_error_deg"),
            "tangent": summarize(cervical_rows, "tangent_direction_error_deg"),
        }, indent=2, ensure_ascii=False))

    worst_pca = sorted(all_rows, key=lambda r: -r["pca_direction_error_deg"])[:10]
    print("\n===== PCA 版方向誤差最大的 10 筆，對照脊柱走向版 =====")
    for r in worst_pca:
        print(f"  {r['case']} label={r['label']:>2}  pca={r['pca_direction_error_deg']:>6.2f}  tangent={r['tangent_direction_error_deg']:>6.2f}")

    (out_dir / "trajectory_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
