"""
讀取 batch_run.py 輸出的 batch_results.csv，繪製：
1. 誤差直方圖：dice、hd95_mm、entry_error_mm、direction_error_deg
2. Bland–Altman 圖：標註（GT）與預測（Pred）之間的一致性
   - 椎體體積（mm3）
   - 螺釘進針點座標 x／y／z（mm）

用法：
    python plot_report.py --csv outputs/batch/batch_results.csv --out outputs/batch/figures
"""

import argparse
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# Windows 常見中文字型，避免中文標籤顯示成方塊
matplotlib.rcParams["font.sans-serif"] = ["Microsoft JhengHei", "Microsoft YaHei", "SimHei", "Arial Unicode MS"]
matplotlib.rcParams["axes.unicode_minus"] = False

HIST_METRICS = [
    ("dice", "Dice 係數", ""),
    ("hd95_mm", "HD95", "mm"),
    ("entry_error_mm", "進針點誤差", "mm"),
    ("direction_error_deg", "方向角度誤差", "deg"),
]

BLAND_ALTMAN_PAIRS = [
    ("gt_volume_mm3", "pred_volume_mm3", "椎體體積", "mm3"),
    ("gt_entry_x_mm", "pred_entry_x_mm", "進針點 X 座標", "mm"),
    ("gt_entry_y_mm", "pred_entry_y_mm", "進針點 Y 座標", "mm"),
    ("gt_entry_z_mm", "pred_entry_z_mm", "進針點 Z 座標", "mm"),
]


def load_rows(csv_path: Path):
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        rows = list(reader)
    if not rows:
        raise SystemExit(f"{csv_path} 沒有任何資料列")
    return rows


def column(rows, key):
    return np.array([float(row[key]) for row in rows], dtype=float)


def plot_histogram(values, title, unit, out_path):
    fig, ax = plt.subplots(figsize=(6, 4))
    ax.hist(values, bins=min(10, max(3, len(values) // 2 or 1)), color="#4C72B0", edgecolor="white")

    mean_v = float(values.mean())
    median_v = float(np.median(values))
    ax.axvline(mean_v, color="#C44E52", linestyle="--", linewidth=1.5, label=f"mean={mean_v:.3g}")
    ax.axvline(median_v, color="#55A868", linestyle=":", linewidth=1.5, label=f"median={median_v:.3g}")

    xlabel = f"{title}（{unit}）" if unit else title
    ax.set_xlabel(xlabel)
    ax.set_ylabel("案例數")
    ax.set_title(f"{title} 分布（n={len(values)}）")
    ax.legend()
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def plot_bland_altman(gt_values, pred_values, title, unit, out_path):
    mean_vals = (gt_values + pred_values) / 2.0
    diff_vals = pred_values - gt_values  # Pred - GT

    bias = float(diff_vals.mean())
    std = float(diff_vals.std(ddof=1)) if len(diff_vals) > 1 else 0.0
    upper_loa = bias + 1.96 * std
    lower_loa = bias - 1.96 * std

    fig, ax = plt.subplots(figsize=(6, 4))
    ax.scatter(mean_vals, diff_vals, color="#4C72B0", edgecolor="white", s=60, zorder=3)

    ax.axhline(bias, color="#C44E52", linestyle="-", linewidth=1.5, label=f"bias={bias:.3g}")
    ax.axhline(upper_loa, color="#55A868", linestyle="--", linewidth=1.2, label=f"+1.96 SD={upper_loa:.3g}")
    ax.axhline(lower_loa, color="#55A868", linestyle="--", linewidth=1.2, label=f"-1.96 SD={lower_loa:.3g}")

    unit_label = f"（{unit}）" if unit else ""
    ax.set_xlabel(f"(GT + Pred) / 2 {unit_label}")
    ax.set_ylabel(f"Pred - GT {unit_label}")
    ax.set_title(f"Bland–Altman：{title}（n={len(mean_vals)}）")
    ax.legend(loc="best", fontsize=8)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description="繪製誤差直方圖與 Bland–Altman 圖")
    parser.add_argument("--csv", required=True, help="batch_run.py 輸出的 batch_results.csv 路徑")
    parser.add_argument("--out", default="outputs/batch/figures", help="圖片輸出資料夾")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = load_rows(csv_path)
    print(f"讀取 {len(rows)} 筆案例結果：{csv_path}")

    for key, title, unit in HIST_METRICS:
        values = column(rows, key)
        out_path = out_dir / f"hist_{key}.png"
        plot_histogram(values, title, unit, out_path)
        print(f"[直方圖] {title} -> {out_path}")

    for gt_key, pred_key, title, unit in BLAND_ALTMAN_PAIRS:
        gt_values = column(rows, gt_key)
        pred_values = column(rows, pred_key)
        out_path = out_dir / f"bland_altman_{gt_key.replace('gt_', '')}.png"
        plot_bland_altman(gt_values, pred_values, title, unit, out_path)
        print(f"[Bland-Altman] {title} -> {out_path}")

    print(f"\n全部圖片已輸出到：{out_dir}")


if __name__ == "__main__":
    main()
