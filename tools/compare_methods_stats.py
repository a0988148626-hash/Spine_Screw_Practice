"""
比較兩組 batch_run.py 輸出（例如自製方法 vs TotalSegmentator）在 dice／
entry_error_mm／direction_error_deg 上是否有統計上站得住腳的差異，而不是只看
點估計數字的大小。

統計方法（文獻依據）：
- dice 是有界 0-1、非常態分布的量測值，且逐案例配對（同一 case+label 在兩個方法
  下各有一個值），用 paired Wilcoxon signed-rank test（不是 t-test）；entry_error_mm
  ／direction_error_deg 同樣逐案例配對，一併用同一套檢定方式處理，不假設常態。
- 信賴區間另外用 bootstrap percentile method 報（mean 跟 median 都報，2.5th/97.5th
  百分位，1000-10000 次重抽樣）。同一個 case 底下通常有多個 label（多個椎體），
  bootstrap 要以 case 為單位重抽——重抽的是 case ID 清單，取出後該 case 底下所有
  label 的列一起進入這次重抽樣——否則逐 label 重抽會把「同一個 case 內的列彼此
  相關」誤當成獨立觀測，低估真正的變異、讓信賴區間假窄（這跟 disc-herniation-practice
  專案那邊以病患為單位做 bootstrap 是同一個理由）。
- 一次做「整體 + 3 個區域（頸椎/胸椎/腰椎，沿用 analyze_by_region.py 的 REGIONS／
  region_of 定義）」x「3 個指標」= 12 組比較，用 Holm-Bonferroni 校正 family-wise
  error rate，避免多重比較膨脹偽陽性。

用法：
    python tools/compare_methods_stats.py \\
        --csv-a outputs/batch_v6_trajectory/batch_results.csv --label-a "自製方法(v6)" \\
        --csv-b outputs/batch_v8_totalsegmentator/batch_results.csv --label-b "TotalSegmentator(v8)" \\
        --out outputs/compare_v6_vs_v8_stats.txt
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

METRIC_KEYS = ["dice", "entry_error_mm", "direction_error_deg"]

# 跟 tools/analyze_by_region.py 的 REGIONS／region_of 定義一致，方便兩邊的區域
# 統計直接對照。
REGIONS = [
    (range(1, 8), "頸椎 C1-C7"),
    (range(8, 20), "胸椎 T1-T12"),
    (range(20, 26), "腰椎 L1-L6"),
]


def region_of(label):
    for rng, name in REGIONS:
        if label in rng:
            return name
    return "其他（非標準椎體標籤）"


def holm_bonferroni(pvals):
    """Holm-Bonferroni 逐步校正，回傳跟輸入同順序排列、已套用單調性的校正後 p 值。"""
    pvals = np.asarray(pvals, dtype=float)
    n = len(pvals)
    order = np.argsort(pvals)
    adjusted = np.empty(n)
    running_max = 0.0
    for rank, idx in enumerate(order):
        candidate = (n - rank) * pvals[idx]
        running_max = max(running_max, candidate)
        adjusted[idx] = min(running_max, 1.0)
    return adjusted


def bootstrap_diff_ci(diff, case_ids, n_boot=2000, alpha=0.95, seed=0):
    """對差值（B-A）做 case 層級 bootstrap percentile CI，同時回傳 mean／median 的 CI。"""
    case_ids = np.asarray(case_ids)
    unique_cases = np.unique(case_ids)
    case_to_idx = {c: np.where(case_ids == c)[0] for c in unique_cases}
    rng = np.random.default_rng(seed)
    means, medians = [], []
    for _ in range(n_boot):
        sampled = rng.choice(unique_cases, size=len(unique_cases), replace=True)
        idx = np.concatenate([case_to_idx[c] for c in sampled])
        vals = diff[idx]
        means.append(vals.mean())
        medians.append(np.median(vals))
    means, medians = np.array(means), np.array(medians)
    lo, hi = (1 - alpha) / 2 * 100, (1 + alpha) / 2 * 100
    return (
        (float(np.percentile(means, lo)), float(np.percentile(means, hi))),
        (float(np.percentile(medians, lo)), float(np.percentile(medians, hi))),
    )


def main():
    parser = argparse.ArgumentParser(
        description="比較兩組 batch_run.py 結果的統計顯著性（paired Wilcoxon + bootstrap CI + Holm 校正）"
    )
    parser.add_argument("--csv-a", required=True, help="方法 A 的 batch_results.csv")
    parser.add_argument("--csv-b", required=True, help="方法 B 的 batch_results.csv")
    parser.add_argument("--label-a", default="方法A")
    parser.add_argument("--label-b", default="方法B")
    parser.add_argument("--out", default="outputs/compare_methods_stats.txt")
    parser.add_argument("--n-boot", type=int, default=2000)
    args = parser.parse_args()

    df_a = pd.read_csv(args.csv_a)
    df_b = pd.read_csv(args.csv_b)
    merged = pd.merge(df_a, df_b, on=["case", "label"], suffixes=("_a", "_b"))
    if merged.empty:
        raise SystemExit("兩個 CSV 在 case+label 上沒有任何配對，無法比較")
    merged["region"] = merged["label"].apply(region_of)

    lines = []

    def log(s=""):
        print(s)
        lines.append(s)

    log("=== 兩組分割方法的統計檢定：paired Wilcoxon signed-rank test + bootstrap CI ===")
    log(f"A = {args.label_a}（{args.csv_a}）")
    log(f"B = {args.label_b}（{args.csv_b}）")
    log(f"配對鍵：case + label；配對成功 {len(merged)} 筆（A 全部 {len(df_a)} 筆、B 全部 {len(df_b)} 筆）")
    log(f"bootstrap：n_boot={args.n_boot}，case 層級重抽，percentile method 95% CI")
    log("多重比較校正：整體 + 3 區域（頸椎/胸椎/腰椎）x 3 指標 = 12 組比較，Holm-Bonferroni")
    log("")

    groups_to_test = [("整體", merged)] + [
        (name, merged[merged["region"] == name]) for _, name in REGIONS
    ]

    family_labels, family_pvals, family_extra = [], [], []

    for group_name, sub in groups_to_test:
        log(f"--- {group_name}（n={len(sub)}） ---")
        if len(sub) < 2:
            log("  樣本數不足，跳過")
            log("")
            continue
        for metric in METRIC_KEYS:
            a_vals = sub[f"{metric}_a"].to_numpy(dtype=float)
            b_vals = sub[f"{metric}_b"].to_numpy(dtype=float)
            diff = b_vals - a_vals
            case_ids = sub["case"].to_numpy()

            try:
                stat, p_raw = wilcoxon(a_vals, b_vals)
            except ValueError as exc:
                # 差值全部為 0 之類的退化情形（wilcoxon 無法定義），誠實記錄跳過
                # 的原因，不假裝算出一個數字。
                log(f"  {metric:22s} Wilcoxon 無法計算（{exc}）")
                continue

            mean_ci, median_ci = bootstrap_diff_ci(diff, case_ids, n_boot=args.n_boot, seed=0)
            label = f"{group_name}｜{metric}"
            family_labels.append(label)
            family_pvals.append(p_raw)
            family_extra.append({
                "group": group_name, "metric": metric,
                "mean_a": float(a_vals.mean()), "mean_b": float(b_vals.mean()),
                "median_a": float(np.median(a_vals)), "median_b": float(np.median(b_vals)),
            })
            log(f"  {metric:22s} A mean/median={a_vals.mean():.3f}/{np.median(a_vals):.3f}  "
                f"B mean/median={b_vals.mean():.3f}/{np.median(b_vals):.3f}")
            log(f"  {'':22s} Δmean(B-A)={diff.mean():+.3f} 95%CI=[{mean_ci[0]:+.3f},{mean_ci[1]:+.3f}]  "
                f"Δmedian(B-A)={float(np.median(diff)):+.3f} 95%CI=[{median_ci[0]:+.3f},{median_ci[1]:+.3f}]")
            log(f"  {'':22s} Wilcoxon statistic={stat:.1f}  raw p={p_raw:.4g}")
        log("")

    log(f"=== Holm-Bonferroni 校正總表（{len(family_pvals)} 組比較） ===")
    adjusted = holm_bonferroni(family_pvals) if family_pvals else np.array([])
    for label, p_raw, p_adj in zip(family_labels, family_pvals, adjusted):
        verdict = "顯著" if p_adj < 0.05 else "不顯著"
        log(f"  {label:28s} raw p={p_raw:.4g}  Holm-adjusted p={p_adj:.4g}  "
            f"（adjusted p<0.05 → {verdict}）")
    log("")

    n_sig = int(sum(1 for p in adjusted if p < 0.05))
    log(f"校正後顯著的比較：{n_sig}/{len(adjusted)}")

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n已輸出：{out_path}")


if __name__ == "__main__":
    main()
