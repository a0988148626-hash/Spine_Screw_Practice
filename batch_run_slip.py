"""
批次量測「相鄰椎體相對位移」（脊椎滑脫 spondylolisthesis Meyerding 分級練習），
延伸現有椎體分割成果：對每個案例裡 VerSe 標籤編號相鄰的椎體配對（例如 label 20&21、
21&22...），分別用 GT 遮罩與預測遮罩（segment_bone_component 的分割結果）各算一次
滑脫百分比與分級，輸出逐配對 CSV，供 plot_slip_report.py 比較 GT／Pred 一致性。

資料夾版面、案例搜尋與 --labels 以外的 CLI 風格沿用 batch_run.py（直接重用其
find_cases／labels_in_case，不重寫一份）。

用法：
    python batch_run_slip.py --data-dir data/verse --out outputs/batch_slip
"""

import argparse
import csv
import json
from pathlib import Path

from batch_run import find_cases, labels_in_case
from src.io_utils import load_pair
from src.segment import seed_from_mask, segment_bone_component
from src.adjacent_displacement import adjacent_displacement

FIELDNAMES = [
    "case", "label_upper", "label_lower",
    "gt_displacement_mm", "pred_displacement_mm",
    "gt_ap_diameter_mm", "pred_ap_diameter_mm",
    "gt_slip_percent", "pred_slip_percent",
    "gt_grade", "pred_grade",
]


def segment_case_labels(ct, seg, spacing, labels):
    """對案例裡每個標籤分別算 GT 遮罩與預測遮罩，回傳 {label: (gt_mask, pred_mask)}。

    segment_bone_component 對某個標籤失敗時（搜尋範圍內找不到骨骼等已知錯誤），
    記錄到 errors 並跳過該標籤，不中斷整個案例（風格對應 batch_run.py 逐案例的錯誤處理）。
    """
    masks = {}
    errors = []
    for label in labels:
        gt_mask = seg == label
        if not gt_mask.any():
            continue
        try:
            seed = seed_from_mask(gt_mask)
            pred_mask = segment_bone_component(ct, seed, spacing=spacing)
            masks[label] = (gt_mask, pred_mask)
        except Exception as exc:
            errors.append({"label": label, "error": str(exc)})
    return masks, errors


def main():
    parser = argparse.ArgumentParser(description="批次量測相鄰椎體相對位移（Meyerding 分級練習）")
    parser.add_argument("--data-dir", required=True, help="存放 VerSe CT／標註的資料夾")
    parser.add_argument("--out", default="outputs/batch_slip", help="輸出資料夾")
    args = parser.parse_args()

    data_dir = Path(args.data_dir)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    cases = find_cases(data_dir)
    if not cases:
        raise SystemExit(f"在 {data_dir} 找不到任何符合的案例")

    rows = []
    errors = []

    for ct_path, seg_path, case_id in cases:
        try:
            ct, seg, affine, spacing = load_pair(ct_path, seg_path)
        except Exception as exc:
            errors.append({"case": case_id, "label": None, "error": str(exc)})
            print(f"[失敗] {case_id}：{exc}")
            continue

        labels = labels_in_case(seg_path)
        masks, seg_errors = segment_case_labels(ct, seg, spacing, labels)
        for e in seg_errors:
            errors.append({"case": case_id, **e})
            print(f"[跳過] {case_id} label={e['label']}：{e['error']}")

        # VerSe 標籤編號沿脊柱由上往下遞增，label 與 label+1 若同時存在即視為相鄰椎體
        # （label 為上位椎體，label+1 為下位椎體），不需要額外的解剖知識庫。
        for label in labels:
            label_lower = label + 1
            if label not in masks or label_lower not in masks:
                continue
            gt_upper, pred_upper = masks[label]
            gt_lower, pred_lower = masks[label_lower]
            try:
                gt_result = adjacent_displacement(gt_upper, gt_lower, affine)
                pred_result = adjacent_displacement(pred_upper, pred_lower, affine)
            except Exception as exc:
                errors.append({"case": case_id, "label": f"{label}-{label_lower}", "error": str(exc)})
                print(f"[失敗] {case_id} label={label}-{label_lower}：{exc}")
                continue

            rows.append({
                "case": case_id,
                "label_upper": label,
                "label_lower": label_lower,
                "gt_displacement_mm": gt_result["displacement_mm"],
                "pred_displacement_mm": pred_result["displacement_mm"],
                "gt_ap_diameter_mm": gt_result["ap_diameter_mm"],
                "pred_ap_diameter_mm": pred_result["ap_diameter_mm"],
                "gt_slip_percent": gt_result["slip_percent"],
                "pred_slip_percent": pred_result["slip_percent"],
                "gt_grade": gt_result["grade"],
                "pred_grade": pred_result["grade"],
            })
            print(
                f"[完成] {case_id} {label}-{label_lower} "
                f"GT={gt_result['slip_percent']}%({gt_result['grade']}) "
                f"Pred={pred_result['slip_percent']}%({pred_result['grade']})"
            )

    csv_path = out_dir / "slip_results.csv"
    if rows:
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=FIELDNAMES)
            writer.writeheader()
            writer.writerows(rows)
        print(f"\n已輸出逐配對結果：{csv_path}")
    else:
        print("\n沒有任何相鄰椎體配對成功，未輸出 CSV")

    if errors:
        errors_path = out_dir / "slip_errors.json"
        errors_path.write_text(json.dumps(errors, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"失敗／跳過紀錄已輸出：{errors_path}")

    print(f"\n共 {len(rows)} 組相鄰椎體配對（{len(cases)} 個案例）")


if __name__ == "__main__":
    main()
