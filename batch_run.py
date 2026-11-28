"""
批次執行多個 VerSe 案例的椎體分割與螺釘規劃，輸出逐案例 CSV 與統計摘要（mean／std／中位數／分位數）。

支援兩種資料夾版面：
    1. 扁平目錄（例如 tools/make_synthetic_case.py 產生的合成資料）：
       <data_dir>/<case>_ct.nii.gz
       <data_dir>/<case>_seg-vert_msk.nii.gz
    2. VerSe 官方下載的 BIDS 版面（<data_dir> 底下有 rawdata/、derivatives/ 兩個子資料夾）：
       <data_dir>/rawdata/<case>/<case>_ct.nii.gz
       <data_dir>/derivatives/<case>/<case>_seg-vert_msk.nii.gz

用法：
    python batch_run.py --data-dir data/verse --out outputs/batch
    python batch_run.py --data-dir data/verse --labels 20,21,22 --out outputs/batch
"""

import argparse
import csv
import json
from pathlib import Path

import nibabel as nib
import numpy as np

from src.pipeline import run_case_all_labels

CT_SUFFIX = "_ct.nii.gz"
SEG_SUFFIX = "_seg-vert_msk.nii.gz"

METRIC_KEYS = ["dice", "hd95_mm", "entry_error_mm", "direction_error_deg"]


def find_cases(data_dir: Path):
    """在 data_dir 底下尋找 (ct_path, seg_path, case_id) 配對，缺標註的案例會跳過並提示。

    若 data_dir 底下有 rawdata/ 與 derivatives/ 子資料夾（VerSe 官方下載版面），
    改用 BIDS 版面搜尋；否則視為扁平目錄（合成資料的版面）。
    """
    rawdata_dir = data_dir / "rawdata"
    derivatives_dir = data_dir / "derivatives"
    if rawdata_dir.is_dir() and derivatives_dir.is_dir():
        return _find_cases_bids(rawdata_dir, derivatives_dir)
    return _find_cases_flat(data_dir)


def _find_cases_flat(data_dir: Path):
    cases = []
    for ct_path in sorted(data_dir.glob(f"*{CT_SUFFIX}")):
        case_id = ct_path.name[: -len(CT_SUFFIX)]
        seg_path = data_dir / f"{case_id}{SEG_SUFFIX}"
        if seg_path.exists():
            cases.append((ct_path, seg_path, case_id))
        else:
            print(f"[跳過] {case_id}：找不到對應標註 {seg_path.name}")
    return cases


def _find_cases_bids(rawdata_dir: Path, derivatives_dir: Path):
    cases = []
    for ct_path in sorted(rawdata_dir.glob(f"*/*{CT_SUFFIX}")):
        case_id = ct_path.name[: -len(CT_SUFFIX)]
        seg_path = derivatives_dir / case_id / f"{case_id}{SEG_SUFFIX}"
        if seg_path.exists():
            cases.append((ct_path, seg_path, case_id))
        else:
            print(f"[跳過] {case_id}：找不到對應標註 {seg_path.name}")
    return cases


def labels_in_case(seg_path: Path):
    """讀取標註檔案，回傳其中所有非 0 的標籤值（用於未指定 --labels 時自動處理每個案例的全部椎體）。"""
    seg_img = nib.load(str(seg_path))
    seg = np.asanyarray(seg_img.dataobj)
    return sorted(int(v) for v in np.unique(seg) if v != 0)


def summarize(rows, key):
    values = np.array([row[key] for row in rows], dtype=float)
    if values.size == 0:
        return {"n": 0}
    return {
        "n": int(values.size),
        "mean": round(float(values.mean()), 4),
        "std": round(float(values.std(ddof=1)) if values.size > 1 else 0.0, 4),
        "median": round(float(np.median(values)), 4),
        "p25": round(float(np.percentile(values, 25)), 4),
        "p75": round(float(np.percentile(values, 75)), 4),
        "min": round(float(values.min()), 4),
        "max": round(float(values.max()), 4),
    }


def main():
    parser = argparse.ArgumentParser(description="批次執行椎體分割與螺釘規劃，輸出逐案例 CSV 與統計摘要")
    parser.add_argument("--data-dir", required=True, help="存放 VerSe CT／標註的資料夾")
    parser.add_argument(
        "--labels",
        default=None,
        help="要處理的標籤值，逗號分隔（例如 20,21,22）；省略則自動處理每個案例標註中出現的所有標籤",
    )
    parser.add_argument("--out", default="outputs/batch", help="輸出資料夾（CSV、統計摘要、預測遮罩）")
    parser.add_argument(
        "--no-masks",
        action="store_true",
        help="不輸出每案例的預測遮罩 NIfTI 與單筆 JSON（只留批次 CSV／摘要，省空間）",
    )
    parser.add_argument(
        "--backend",
        choices=["totalsegmentator", "own"],
        default="totalsegmentator",
        help="分割 backbone。預設 totalsegmentator（v8，見 README「用 TotalSegmentator 驗證...」"
             "一節；需要網路下載模型權重、torch／totalsegmentator 依賴，CPU 上一案例約 20-30 秒）。"
             "own 是 v1-v6 原本的 HU+橢球近似，純 numpy/scipy、不需要額外依賴或網路，但準確度明顯較低。",
    )
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    cases = find_cases(data_dir)
    if not cases:
        raise SystemExit(f"在 {data_dir} 找不到任何符合 *{CT_SUFFIX} / *{SEG_SUFFIX} 的案例")

    requested_labels = [int(x) for x in args.labels.split(",")] if args.labels else None

    rows = []
    errors = []

    for ct_path, seg_path, case_id in cases:
        # run_case_all_labels 一次載入整個案例、處理案例內所有標籤：方向估計需要
        # 同案例內前後相鄰椎體的質心（見 src/pipeline.py 的 v6 說明），所以即使用
        # --labels 只想要部分標籤的結果，仍要讓它看到整個案例才能正確建立鄰居關係，
        # 篩選改成在這裡依 requested_labels 篩選輸出，不透過參數跳過其他標籤的分割。
        try:
            case_results = run_case_all_labels(
                str(ct_path),
                str(seg_path),
                out_dir=None if args.no_masks else out_dir,
                save_outputs=not args.no_masks,
                backend=args.backend,
            )
        except Exception as exc:
            errors.append({"case": case_id, "label": None, "error": str(exc)})
            print(f"[失敗] {case_id}（整個案例）：{exc}")
            continue

        results_by_label = {r["label"]: r for r in case_results}
        target_labels = requested_labels if requested_labels is not None else sorted(results_by_label)
        for label in target_labels:
            result = results_by_label.get(label)
            if result is None:
                errors.append({"case": case_id, "label": label, "error": "分割失敗或標註中找不到該標籤"})
                print(f"[失敗] {case_id} label={label}：分割失敗或標註中找不到該標籤")
                continue
            rows.append(result)
            print(f"[完成] {case_id} label={label} dice={result['dice']}")

    csv_path = out_dir / "batch_results.csv"
    if rows:
        extra_fields = [
            "gt_volume_mm3", "pred_volume_mm3",
            "gt_entry_x_mm", "gt_entry_y_mm", "gt_entry_z_mm",
            "pred_entry_x_mm", "pred_entry_y_mm", "pred_entry_z_mm",
        ]
        fieldnames = ["case", "label"] + METRIC_KEYS + extra_fields
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in rows:
                flat = {k: row[k] for k in ["case", "label"] + METRIC_KEYS}
                flat["gt_volume_mm3"] = row["gt_volume_mm3"]
                flat["pred_volume_mm3"] = row["pred_volume_mm3"]
                flat["gt_entry_x_mm"], flat["gt_entry_y_mm"], flat["gt_entry_z_mm"] = row["gt_entry_mm"]
                flat["pred_entry_x_mm"], flat["pred_entry_y_mm"], flat["pred_entry_z_mm"] = row["pred_entry_mm"]
                writer.writerow(flat)
        print(f"\n已輸出逐案例結果：{csv_path}")
    else:
        print("\n沒有任何案例成功執行，未輸出 CSV")

    summary = {key: summarize(rows, key) for key in METRIC_KEYS}
    summary["n_cases"] = len(cases)
    summary["n_success"] = len(rows)
    summary["n_failed"] = len(errors)

    summary_path = out_dir / "batch_summary.json"
    summary_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")

    if errors:
        errors_path = out_dir / "batch_errors.json"
        errors_path.write_text(json.dumps(errors, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"失敗案例已記錄：{errors_path}")

    print("\n===== 統計摘要 =====")
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    print(f"\n完整摘要：{summary_path}")


if __name__ == "__main__":
    main()
