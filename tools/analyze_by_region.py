"""
依脊椎區域（頸椎 1-7／胸椎 8-19／腰椎 20-25）分別統計 batch_run.py 輸出的誤差指標。

README「限制」一節提到：`bone_hu`／`max_radius_mm`／`posterior_stretch` 只在腰椎、胸椎
案例上網格搜尋校準過，從沒針對體積明顯較小的頸椎另外調整或分開驗證；這個工具把
batch_results.csv 按區域拆開統計，用來驗證這個已知缺口的實際影響有多大。

用法：
    python tools/analyze_by_region.py --csv outputs/batch/batch_results.csv
"""

import argparse

import pandas as pd

REGIONS = [
    (range(1, 8), "頸椎 C1-C7 (label 1-7)"),
    (range(8, 20), "胸椎 T1-T12 (label 8-19)"),
    (range(20, 26), "腰椎 L1-L6 (label 20-25)"),
]
METRIC_KEYS = ["dice", "hd95_mm", "entry_error_mm", "direction_error_deg"]


def region_of(label):
    for rng, name in REGIONS:
        if label in rng:
            return name
    return "其他（非標準椎體標籤）"


def main():
    parser = argparse.ArgumentParser(description="依脊椎區域分層統計 batch_run.py 的誤差指標")
    parser.add_argument("--csv", required=True, help="batch_run.py 輸出的 batch_results.csv")
    args = parser.parse_args()

    df = pd.read_csv(args.csv)
    df["region"] = df["label"].apply(region_of)

    print(f"總案例數：{len(df)}\n")
    for _, name in REGIONS:
        sub = df[df["region"] == name]
        if sub.empty:
            print(f"=== {name}：無資料 ===\n")
            continue
        print(f"=== {name}（n={len(sub)}） ===")
        stats = sub[METRIC_KEYS].agg(["mean", "median", "std", "min", "max"]).round(3)
        print(stats)
        print()


if __name__ == "__main__":
    main()
