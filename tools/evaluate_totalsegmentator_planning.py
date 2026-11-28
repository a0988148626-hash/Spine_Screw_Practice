"""
把 TotalSegmentator 的分割遮罩接到既有的 plan_screw 規劃層，取代自製 HU+橢球法，
回答「分割準確度大幅提升後，下游的進針點／方向規劃準確度有沒有跟著變好，還是
規劃邏輯本身（entry=後方表面點、direction=脊柱走向近似）才是真正的瓶頸」。

跟 tools/evaluate_totalsegmentator.py 的差異：那個工具只比較 dice（分割準確度），
這個工具進一步把 TotalSegmentator 的遮罩餵進 plan_screw，用跟 src/pipeline.py
run_case_all_labels() 一樣的方向估計邏輯（中間椎體用脊柱走向、邊界椎體維持 PCA），
算出 entry_error_mm／direction_error_deg，跟 outputs/batch_v6_trajectory/ 的自製
方法結果（同一批案例、同一個 GT）直接對照。

用法：
    python tools/evaluate_totalsegmentator_planning.py --data-dir data/verse --out outputs/totalsegmentator_planning
"""

import argparse
import csv
import json
import subprocess
import tempfile
from pathlib import Path

import nibabel as nib
import numpy as np

from batch_run import find_cases
from src.io_utils import load_pair
from src.plan import plan_screw, neighbor_tangent_direction
from src.metrics import dice, angle_deg

TS_TO_VERSE_LABEL = {
    50: 1, 49: 2, 48: 3, 47: 4, 46: 5, 45: 6, 44: 7,
    43: 8, 42: 9, 41: 10, 40: 11, 39: 12, 38: 13, 37: 14,
    36: 15, 35: 16, 34: 17, 33: 18, 32: 19,
    31: 20, 30: 21, 29: 22, 28: 23, 27: 24,
}


def run_totalsegmentator(ct_path: Path, out_nifti: Path):
    subprocess.run(
        ["TotalSegmentator", "-i", str(ct_path), "-o", str(out_nifti),
         "--fast", "-ml", "-ta", "total", "-q"],
        check=True,
    )


def process_case(ct_path, seg_path, case_id, work_dir: Path):
    out_nifti = work_dir / f"{case_id}_total.nii.gz"
    run_totalsegmentator(Path(ct_path), out_nifti)

    ts_img = nib.as_closest_canonical(nib.load(str(out_nifti)))
    ts_data = np.asanyarray(ts_img.dataobj).astype(np.int32)

    ct, seg, affine, spacing = load_pair(str(ct_path), str(seg_path))
    if ts_data.shape != seg.shape:
        print(f"[跳過] {case_id}：TotalSegmentator 輸出形狀 {ts_data.shape} 跟標註 {seg.shape} 不一致")
        return []

    gt_labels = sorted(int(v) for v in np.unique(seg) if v != 0)
    entries = []
    for verse_label in gt_labels:
        ts_label = next((k for k, v in TS_TO_VERSE_LABEL.items() if v == verse_label), None)
        if ts_label is None:
            continue
        gt_mask = seg == verse_label
        pred_mask = ts_data == ts_label
        if not pred_mask.any():
            continue
        plan_gt = plan_screw(gt_mask, affine)
        plan_pred = plan_screw(pred_mask, affine)
        entries.append({
            "label": verse_label, "gt_mask": gt_mask, "pred_mask": pred_mask,
            "plan_gt": plan_gt, "plan_pred": plan_pred,
        })

    n = len(entries)
    gt_centroids = [e["plan_gt"]["centroid"] for e in entries]
    pred_centroids = [e["plan_pred"]["centroid"] for e in entries]

    rows = []
    for i, e in enumerate(entries):
        if n >= 2 and 0 < i < n - 1:
            gt_direction = neighbor_tangent_direction(gt_centroids, i)
            pred_direction = neighbor_tangent_direction(pred_centroids, i)
        else:
            gt_direction = e["plan_gt"]["direction"]
            pred_direction = e["plan_pred"]["direction"]

        plan_gt, plan_pred = e["plan_gt"], e["plan_pred"]
        rows.append({
            "case": case_id,
            "label": e["label"],
            "dice_ts": round(dice(e["pred_mask"], e["gt_mask"]), 4),
            "entry_error_mm_ts": round(float(np.linalg.norm(plan_pred["entry"] - plan_gt["entry"])), 2),
            "direction_error_deg_ts": round(angle_deg(pred_direction, gt_direction), 2),
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description="用 TotalSegmentator 遮罩跑規劃層，跟自製方法對照")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--out", default="outputs/totalsegmentator_planning")
    parser.add_argument("--own-csv", default=None,
                         help="自製方法 v6 的 batch_results.csv，提供時輸出多一欄方便直接對照")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    own = {}
    if args.own_csv:
        import pandas as pd
        own_df = pd.read_csv(args.own_csv)
        own = {(r["case"], int(r["label"])): (r["dice"], r["entry_error_mm"], r["direction_error_deg"])
               for _, r in own_df.iterrows()}

    cases = find_cases(data_dir)
    print(f"共 {len(cases)} 個案例")

    all_rows = []
    with tempfile.TemporaryDirectory() as tmp:
        work_dir = Path(tmp)
        for i, (ct_path, seg_path, case_id) in enumerate(cases):
            try:
                rows = process_case(ct_path, seg_path, case_id, work_dir)
            except subprocess.CalledProcessError as exc:
                print(f"[失敗] {case_id}：{exc}")
                continue
            for r in rows:
                own_vals = own.get((case_id, r["label"]))
                if own_vals:
                    r["dice_own"], r["entry_error_mm_own"], r["direction_error_deg_own"] = own_vals
                else:
                    r["dice_own"] = r["entry_error_mm_own"] = r["direction_error_deg_own"] = None
            all_rows.extend(rows)
            print(f"[{i+1}/{len(cases)}] {case_id}：{len(rows)} 筆")

    csv_path = out_dir / "totalsegmentator_planning_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        fieldnames = list(all_rows[0].keys())
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"\n已輸出：{csv_path}")

    def summarize(key):
        vals = np.array([r[key] for r in all_rows if r.get(key) is not None], dtype=float)
        if vals.size == 0:
            return None
        return {"n": int(vals.size), "mean": round(float(vals.mean()), 4), "median": round(float(np.median(vals)), 4)}

    summary = {
        "dice_ts": summarize("dice_ts"),
        "entry_error_mm_ts": summarize("entry_error_mm_ts"),
        "direction_error_deg_ts": summarize("direction_error_deg_ts"),
        "dice_own": summarize("dice_own"),
        "entry_error_mm_own": summarize("entry_error_mm_own"),
        "direction_error_deg_own": summarize("direction_error_deg_own"),
    }
    print("\n===== 整體比較 =====")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    (out_dir / "totalsegmentator_planning_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
