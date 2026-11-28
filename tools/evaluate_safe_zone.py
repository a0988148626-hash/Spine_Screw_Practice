"""
用「進針點→椎體質心」近似的螺釘軌跡，跟文獻的橫切角／矢狀角安全範圍比對
（見 src/safe_zone.py 開頭說明：這跟 plan_screw 既有的 `direction_error_deg`
是不同的幾何量，不是取代關係）。

對 GT 跟預測分別計算、分別檢查是否落在文獻範圍內：
    - GT 落在範圍內的比例，是在驗證「VerSe 這批真實資料跟文獻描述的解剖學是否
      一致」（如果 GT 自己都大量落在範圍外，代表這套文獻範圍或角度定義本身就
      不適用於這批資料，不能怪分割/規劃）。
    - 預測落在範圍內的比例，才是「這個分割＋規劃管線的輸出是否落在臨床上合理
      的軌跡區間」。
    - GT／預測的範圍內外判定是否一致，衡量分割誤差有沒有把一個本來合理的軌跡
      帶出安全範圍（或反過來，把一個本來不合理的軌跡誤判成合理）。

用法：
    python tools/evaluate_safe_zone.py --data-dir data/verse --out outputs/safe_zone
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from batch_run import find_cases
from src.io_utils import load_pair
from src.segment import seed_from_mask, segment_bone_component, params_for_label
from src.plan import plan_screw
from src.safe_zone import screw_trajectory_angles, in_transverse_range, sagittal_sign_matches


def process_case(ct_path, seg_path, case_id):
    ct, seg, affine, spacing = load_pair(str(ct_path), str(seg_path))
    labels = sorted(int(v) for v in np.unique(seg) if v != 0)

    rows = []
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

        gt_trans, gt_sag = screw_trajectory_angles(plan_gt["entry"], plan_gt["centroid"])
        pred_trans, pred_sag = screw_trajectory_angles(plan_pred["entry"], plan_pred["centroid"])

        gt_trans_ok = in_transverse_range(label, gt_trans)
        pred_trans_ok = in_transverse_range(label, pred_trans)
        gt_sag_ok = sagittal_sign_matches(label, gt_sag)
        pred_sag_ok = sagittal_sign_matches(label, pred_sag)

        rows.append({
            "case": case_id, "label": label,
            "gt_transverse_deg": round(gt_trans, 2), "pred_transverse_deg": round(pred_trans, 2),
            "gt_sagittal_deg": round(gt_sag, 2), "pred_sagittal_deg": round(pred_sag, 2),
            "gt_transverse_in_range": gt_trans_ok, "pred_transverse_in_range": pred_trans_ok,
            "gt_sagittal_sign_ok": gt_sag_ok, "pred_sagittal_sign_ok": pred_sag_ok,
        })
    return rows


def rate(rows, key):
    vals = [r[key] for r in rows if r[key] is not None]
    if not vals:
        return None
    return round(sum(vals) / len(vals), 4), len(vals)


def main():
    parser = argparse.ArgumentParser(description="螺釘軌跡（進針點→質心近似）跟文獻安全角度範圍比對")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--out", default="outputs/safe_zone")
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

    csv_path = out_dir / "safe_zone_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        fieldnames = list(all_rows[0].keys())
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"\n已輸出：{csv_path}")

    def region_of(label):
        if label in (1, 2):
            return "C1-C2（不適用）"
        if 3 <= label <= 7:
            return "頸椎 C3-C7"
        if 8 <= label <= 19:
            return "胸椎 T1-T12"
        if 20 <= label <= 24:
            return "腰椎 L1-L5"
        return "其他"

    summary = {}
    for region in ["頸椎 C3-C7", "胸椎 T1-T12", "腰椎 L1-L5"]:
        sub = [r for r in all_rows if region_of(r["label"]) == region]
        summary[region] = {
            "n": len(sub),
            "gt_transverse_in_range_rate": rate(sub, "gt_transverse_in_range"),
            "pred_transverse_in_range_rate": rate(sub, "pred_transverse_in_range"),
            "gt_sagittal_sign_ok_rate": rate(sub, "gt_sagittal_sign_ok"),
            "pred_sagittal_sign_ok_rate": rate(sub, "pred_sagittal_sign_ok"),
        }

    agree = [r for r in all_rows if r["gt_transverse_in_range"] is not None and r["pred_transverse_in_range"] is not None]
    n_agree = sum(1 for r in agree if r["gt_transverse_in_range"] == r["pred_transverse_in_range"])
    summary["整體橫切角 GT/預測範圍內外判定一致率"] = (round(n_agree / len(agree), 4), len(agree)) if agree else None

    print("\n===== 分區統計（(比例, n)，None 表示該區沒有可比對的標籤） =====")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    (out_dir / "safe_zone_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
