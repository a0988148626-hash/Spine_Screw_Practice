"""
拿 TotalSegmentator（基於 nnU-Net、已發表、CPU 可推論的預訓練模型）的椎體分割，
跟這個專案自己寫的 HU 閾值＋橢球近似（src/segment.py）在同一批 VerSe 驗證資料上
直接比較 dice，回答「換成真正訓練過的分割模型能進步多少」。

這個容器沒有 GPU，從零訓練 nnU-Net（官方 3D full-resolution pipeline 預設假設有
GPU）在純 CPU 上不現實，所以不自己訓練，改用 TotalSegmentator 這個已經公開發表、
本身就是用 nnU-Net 訓練出來、支援 CPU 推論的模型做推論，只讀它的輸出跟我們自己的
方法比對，不碰訓練。

用法：
    python tools/evaluate_totalsegmentator.py --data-dir data/verse --out outputs/totalsegmentator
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
from src.metrics import dice

# TotalSegmentator 'total' task的類別編號 -> VerSe 標籤編號（見 totalseg_info -cl -ta total）。
# VerSe 1-7=C1-C7、8-19=T1-T12、20-24=L1-L5；TotalSegmentator 沒有 VerSe 偶爾出現的
# L6（label 25）或骶骨以外的對應類別，這些案例會被跳過（見下方 main() 的統計輸出）。
TS_TO_VERSE_LABEL = {
    50: 1, 49: 2, 48: 3, 47: 4, 46: 5, 45: 6, 44: 7,          # C1-C7
    43: 8, 42: 9, 41: 10, 40: 11, 39: 12, 38: 13, 37: 14,     # T1-T7
    36: 15, 35: 16, 34: 17, 33: 18, 32: 19,                   # T8-T12
    31: 20, 30: 21, 29: 22, 28: 23, 27: 24,                   # L1-L5
}


def run_totalsegmentator(ct_path: Path, out_nifti: Path):
    subprocess.run(
        ["TotalSegmentator", "-i", str(ct_path), "-o", str(out_nifti),
         "--fast", "-ml", "-ta", "total", "-q"],
        check=True,
    )


def reorient_canonical(img):
    return nib.as_closest_canonical(img)


def process_case(ct_path, seg_path, case_id, work_dir: Path):
    out_nifti = work_dir / f"{case_id}_total.nii.gz"
    run_totalsegmentator(ct_path, out_nifti)

    ts_img = reorient_canonical(nib.load(str(out_nifti)))
    gt_img = reorient_canonical(nib.load(str(seg_path)))
    ts_data = np.asanyarray(ts_img.dataobj).astype(np.int32)
    gt_data = np.asanyarray(gt_img.dataobj).astype(np.int32)

    if ts_data.shape != gt_data.shape:
        print(f"[跳過] {case_id}：TotalSegmentator 輸出形狀 {ts_data.shape} 跟標註 {gt_data.shape} 不一致")
        return []

    rows = []
    gt_labels = sorted(int(v) for v in np.unique(gt_data) if v != 0)
    for verse_label in gt_labels:
        ts_label = next((k for k, v in TS_TO_VERSE_LABEL.items() if v == verse_label), None)
        if ts_label is None:
            continue
        gt_mask = gt_data == verse_label
        pred_mask = ts_data == ts_label
        rows.append({
            "case": case_id,
            "label": verse_label,
            "dice_totalsegmentator": round(dice(pred_mask, gt_mask), 4),
            "ts_found_structure": bool(pred_mask.any()),
        })
    return rows


def main():
    parser = argparse.ArgumentParser(description="比較 TotalSegmentator 與自製 HU+橢球分割在 VerSe 上的 dice")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--out", default="outputs/totalsegmentator")
    parser.add_argument("--own-csv", default=None,
                         help="自製方法的 batch_results.csv（例如 outputs/batch_v6_trajectory/batch_results.csv），"
                              "提供時會在輸出 CSV 多一欄 dice_own 方便直接對照")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    own_dice = {}
    if args.own_csv:
        import pandas as pd
        own_df = pd.read_csv(args.own_csv)
        own_dice = {(r["case"], int(r["label"])): r["dice"] for _, r in own_df.iterrows()}

    cases = find_cases(data_dir)
    print(f"共 {len(cases)} 個案例")

    all_rows = []
    with tempfile.TemporaryDirectory() as tmp:
        work_dir = Path(tmp)
        for i, (ct_path, seg_path, case_id) in enumerate(cases):
            try:
                rows = process_case(ct_path, seg_path, case_id, work_dir)
            except subprocess.CalledProcessError as exc:
                print(f"[失敗] {case_id}：TotalSegmentator 執行失敗（{exc}）")
                continue
            for r in rows:
                r["dice_own"] = own_dice.get((case_id, r["label"]))
            all_rows.extend(rows)
            print(f"[{i+1}/{len(cases)}] {case_id}：{len(rows)} 筆")

    csv_path = out_dir / "totalsegmentator_results.csv"
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        fieldnames = ["case", "label", "dice_totalsegmentator", "dice_own", "ts_found_structure"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_rows)
    print(f"\n已輸出：{csv_path}")

    ts_dice = np.array([r["dice_totalsegmentator"] for r in all_rows])
    summary = {
        "n": len(all_rows),
        "totalsegmentator_dice_mean": round(float(ts_dice.mean()), 4),
        "totalsegmentator_dice_median": round(float(np.median(ts_dice)), 4),
    }
    if own_dice:
        matched = [r for r in all_rows if r["dice_own"] is not None]
        own_vals = np.array([r["dice_own"] for r in matched])
        ts_vals = np.array([r["dice_totalsegmentator"] for r in matched])
        summary["own_dice_mean_matched"] = round(float(own_vals.mean()), 4)
        summary["own_dice_median_matched"] = round(float(np.median(own_vals)), 4)
        summary["n_matched"] = len(matched)

    print("\n===== 整體比較 =====")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    (out_dir / "totalsegmentator_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )


if __name__ == "__main__":
    main()
