"""
分析 batch_run.py 輸出的 batch_errors.json：統計失敗原因分類、列出每個失敗案例，
並對照 README 的已知限制給出對應的排查建議。

分類依據是 pipeline 內會丟出的三種已知例外訊息：
- src/io_utils.py  ：CT 與標註形狀不一致
- src/pipeline.py  ：標註中找不到標籤（VerSe 標籤編號問題）
- src/segment.py   ：搜尋範圍內找不到骨骼（HU 閾值分割失敗，常見於骨質疏鬆或金屬植入物）

用法：
    python tools/analyze_errors.py --errors outputs/batch/batch_errors.json
    python tools/analyze_errors.py --errors outputs/batch/batch_errors.json --results outputs/batch/batch_results.csv
"""

import argparse
import csv
import json
import re
from collections import Counter
from pathlib import Path

CATEGORY_RULES = [
    (
        "label_not_found",
        re.compile(r"標註中找不到標籤"),
        "標籤編號錯誤",
        "VerSe 的椎體標籤編號可能與假設不同（run_pipeline.py／batch_run.py 預設腰椎=20）；"
        "請用 3D Slicer 檢視該案例標註裡實際出現的標籤值，或以官方說明為準。",
    ),
    (
        "no_bone_in_radius",
        re.compile(r"搜尋範圍內找不到任何超過 bone_hu 的骨骼體素"),
        "搜尋範圍內找不到骨骼",
        "通常是骨質密度偏低或金屬植入物干擾，讓種子點周圍搜尋範圍內沒有超過 "
        "bone_hu 門檻的體素；可調整 src/segment.py 的 bone_hu（降低門檻）或 max_radius_mm（加大搜尋半徑）後重跑。",
    ),
    (
        "shape_mismatch",
        re.compile(r"CT 與標註形狀不一致"),
        "CT／標註形狀不一致",
        "確認 CT 與標註 NIfTI 是否來自同一案例、同一次重新取樣（resample），"
        "以及檔名配對（<case>_ct.nii.gz／<case>_seg-vert_msk.nii.gz）是否正確。",
    ),
]


def categorize(error_msg: str):
    for key, pattern, title, hint in CATEGORY_RULES:
        if pattern.search(error_msg):
            return key, title, hint
    return "other", "其他錯誤", "錯誤訊息不屬於目前已知的三種分類，請直接查看原始訊息排查。"


def load_errors(path: Path):
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def count_success_rows(results_csv_path: Path):
    with results_csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        return sum(1 for _ in csv.DictReader(f))


def main():
    parser = argparse.ArgumentParser(description="分析 batch_run.py 的失敗案例（batch_errors.json）")
    parser.add_argument("--errors", required=True, help="batch_errors.json 路徑")
    parser.add_argument("--results", default=None, help="batch_results.csv 路徑（選填，用來計算整體失敗率）")
    parser.add_argument("--out", default=None, help="分析結果輸出 JSON 路徑（預設與 --errors 同資料夾）")
    args = parser.parse_args()

    errors_path = Path(args.errors)
    errors = load_errors(errors_path)

    if not errors:
        print(f"{errors_path} 不存在，或沒有任何失敗案例——表示這批全部成功。")
        return

    n_success = count_success_rows(Path(args.results)) if args.results else None

    categorized = []
    for item in errors:
        key, title, hint = categorize(item["error"])
        categorized.append({**item, "category": key, "category_title": title, "hint": hint})

    counter = Counter(c["category_title"] for c in categorized)

    print(f"共 {len(errors)} 筆失敗案例\n")
    print("===== 失敗原因分類統計 =====")
    for title, count in counter.most_common():
        print(f"- {title}：{count} 筆")

    failure_rate = None
    if n_success is not None:
        total = n_success + len(errors)
        failure_rate = len(errors) / total if total else 0.0
        print(f"\n整體失敗率：{len(errors)}/{total}（{failure_rate:.1%}）")

    print("\n===== 逐案例明細與建議 =====")
    for c in categorized:
        print(f"- {c['case']} label={c['label']}：[{c['category_title']}] {c['error']}")
        print(f"    建議：{c['hint']}")

    summary = {
        "n_failed": len(errors),
        "n_success": n_success,
        "failure_rate": failure_rate,
        "by_category": dict(counter.most_common()),
        "cases": categorized,
    }

    out_path = Path(args.out) if args.out else errors_path.with_name("batch_errors_analysis.json")
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\n完整分析已輸出：{out_path}")


if __name__ == "__main__":
    main()
