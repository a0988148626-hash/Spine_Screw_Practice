"""
讀取 batch_run_slip.py 輸出的 slip_results.csv，繪製：
1. Bland–Altman 圖：GT／Pred 滑脫百分比（slip_percent）一致性
2. 分級吻合度長條圖＋統計：GT 與 Pred 的 Meyerding 分級差幾級
   （0＝一致、1＝差一級、2 以上＝差兩級以上）

CSV 讀取、字型設定、Bland–Altman 繪圖直接 import plot_report.py 重用，不重寫一份。

用法：
    python plot_slip_report.py --csv outputs/batch_slip/slip_results.csv --out outputs/batch_slip/figures
"""

import argparse
import json
from pathlib import Path

from plot_report import load_rows, column, plot_bland_altman

import matplotlib.pyplot as plt

GRADE_ORDER = {"I": 0, "II": 1, "III": 2, "IV": 3, "spondyloptosis": 4}


def grade_agreement(rows):
    diffs = [
        abs(GRADE_ORDER[row["gt_grade"]] - GRADE_ORDER[row["pred_grade"]])
        for row in rows
    ]

    n_exact = sum(1 for d in diffs if d == 0)
    n_off_by_one = sum(1 for d in diffs if d == 1)
    n_off_by_two_plus = sum(1 for d in diffs if d >= 2)

    return {
        "n": len(diffs),
        "n_exact_match": n_exact,
        "n_off_by_one": n_off_by_one,
        "n_off_by_two_or_more": n_off_by_two_plus,
        "exact_match_rate": round(n_exact / len(diffs), 4) if diffs else None,
    }


def plot_grade_agreement(stats, out_path):
    labels = ["一致\n(差0級)", "差1級", "差2級以上"]
    counts = [stats["n_exact_match"], stats["n_off_by_one"], stats["n_off_by_two_or_more"]]

    fig, ax = plt.subplots(figsize=(5, 4))
    bars = ax.bar(labels, counts, color=["#55A868", "#DD8452", "#C44E52"])
    for bar, count in zip(bars, counts):
        ax.text(bar.get_x() + bar.get_width() / 2, bar.get_height(), str(count), ha="center", va="bottom")

    ax.set_ylabel("配對數")
    ax.set_title(f"GT／Pred Meyerding 分級吻合度（n={stats['n']}）")
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="繪製相鄰椎體滑脫量測的 Bland–Altman 圖與分級吻合度統計")
    parser.add_argument("--csv", required=True, help="batch_run_slip.py 輸出的 slip_results.csv 路徑")
    parser.add_argument("--out", default="outputs/batch_slip/figures", help="圖片輸出資料夾")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = load_rows(csv_path)
    print(f"讀取 {len(rows)} 筆相鄰椎體配對結果：{csv_path}")

    gt_values = column(rows, "gt_slip_percent")
    pred_values = column(rows, "pred_slip_percent")
    ba_path = out_dir / "bland_altman_slip_percent.png"
    plot_bland_altman(gt_values, pred_values, "滑脫百分比", "%", ba_path)
    print(f"[Bland-Altman] 滑脫百分比 -> {ba_path}")

    stats = grade_agreement(rows)
    grade_path = out_dir / "grade_agreement.png"
    plot_grade_agreement(stats, grade_path)
    print(f"[分級吻合度] -> {grade_path}")

    stats_path = out_dir / "grade_agreement.json"
    stats_path.write_text(json.dumps(stats, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"分級吻合度統計 -> {stats_path}")
    print(json.dumps(stats, indent=2, ensure_ascii=False))

    print(f"\n全部圖片已輸出到：{out_dir}")


if __name__ == "__main__":
    main()
