"""
針對頸椎（label 1-7）網格搜尋 segment_bone_component 的 bone_hu／max_radius_mm／
posterior_stretch，找出比現有「腰椎、胸椎校準出來的」預設值更適合頸椎體積較小、
HU 分布可能不同的參數組合。

為避免在僅有 8 個頸椎案例（38 筆 label）上「網格搜尋、再拿同一批資料報告分數」造成
過擬合風險，依病患（case，不是逐筆 label）切成 train／test：
    TRAIN_CASES：sub-verse041, sub-verse205, sub-verse221, sub-verse252, sub-verse276（17 筆 label）
    TEST_CASES ：sub-verse225, sub-verse230, sub-verse242（21 筆 label，held-out，從未參與網格搜尋）
注意：切分單位是案例而非逐筆 label，因為同一病患的 7 個頸椎在掃描機型、體質上高度相關，
按 label 切分會讓 train／test 之間互相洩漏資訊（跟 classify.py 用 GroupKFold-by-patient
而非逐筆切分是同一個理由）。8 個案例中有 5 筆只含 1 個頸椎 label（可能是局部標註或
BIDS 多序列案例被 batch_run.py 的 _find_cases_bids 跳過其中一序列），因此 17/21 無法
剛好對半，但兩邊都涵蓋多個案例、且 test 端 3 個案例都是完整 7 節頸椎，足以當獨立驗證。

用法：
    python tools/calibrate_cervical_params.py --data-dir data/verse
"""

import argparse
import itertools
import time
from pathlib import Path

import numpy as np

from src.io_utils import load_pair
from src.segment import seed_from_mask, segment_bone_component
from src.plan import plan_screw
from src.metrics import dice, hd95, angle_deg

CT_SUFFIX = "_ct.nii.gz"
SEG_SUFFIX = "_seg-vert_msk.nii.gz"
CERVICAL_LABELS = range(1, 8)

TRAIN_CASES = ["sub-verse041", "sub-verse205", "sub-verse221", "sub-verse252", "sub-verse276"]
TEST_CASES = ["sub-verse225", "sub-verse230", "sub-verse242"]

DEFAULT_PARAMS = dict(bone_hu=20, max_radius_mm=22.0, posterior_stretch=1.7, posterior_axis=1)

BONE_HU_GRID = [0, 10, 20, 30, 50, 80]
MAX_RADIUS_GRID = [8.0, 10.0, 12.0, 14.0, 16.0, 18.0, 20.0]
POSTERIOR_STRETCH_GRID = [1.0, 1.3, 1.6, 1.9, 2.2]


def load_case_labels(data_dir: Path, case_id: str):
    """載入一個案例的 CT／標註（一次），回傳該案例所有頸椎 label 的 (gt_mask, seed) 清單。"""
    ct_path = data_dir / "rawdata" / case_id / f"{case_id}{CT_SUFFIX}"
    seg_path = data_dir / "derivatives" / case_id / f"{case_id}{SEG_SUFFIX}"
    ct, seg, affine, spacing = load_pair(str(ct_path), str(seg_path))
    present = sorted(int(v) for v in np.unique(seg) if v in CERVICAL_LABELS)
    items = []
    for label in present:
        gt_mask = seg == label
        if not gt_mask.any():
            continue
        seed = seed_from_mask(gt_mask)
        items.append((label, gt_mask, seed))
    return ct, affine, spacing, items


def evaluate_dice_only(cases_loaded, params):
    """只算 dice（跳過 hd95／plan_screw，兩者在大體積 CT 上要價數秒，是已知效能瓶頸）。
    用於網格搜尋階段快速篩選候選參數；plan_screw 操作全體積陣列同樣偏慢，
    方向誤差留到 evaluate_full 再算少量候選即可。"""
    rows = []
    for case_id, ct, affine, spacing, items in cases_loaded:
        for label, gt_mask, seed in items:
            try:
                pred_mask = segment_bone_component(ct, seed, spacing=spacing, **params)
            except ValueError:
                rows.append({"case": case_id, "label": label, "dice": 0.0})
                continue
            rows.append({"case": case_id, "label": label, "dice": dice(pred_mask, gt_mask)})
    return rows


def evaluate_full(cases_loaded, params):
    """算完整指標（dice／hd95／方向誤差），只用在少量最終候選上（見上方效能說明）。"""
    rows = []
    for case_id, ct, affine, spacing, items in cases_loaded:
        for label, gt_mask, seed in items:
            try:
                pred_mask = segment_bone_component(ct, seed, spacing=spacing, **params)
            except ValueError:
                rows.append({"case": case_id, "label": label, "dice": 0.0,
                             "hd95_mm": np.nan, "direction_error_deg": np.nan})
                continue
            plan_gt = plan_screw(gt_mask, affine)
            plan_pred = plan_screw(pred_mask, affine)
            rows.append({
                "case": case_id,
                "label": label,
                "dice": dice(pred_mask, gt_mask),
                "hd95_mm": hd95(pred_mask, gt_mask, spacing),
                "direction_error_deg": angle_deg(plan_pred["direction"], plan_gt["direction"]),
            })
    return rows


def summarize(rows):
    dice_vals = np.array([r["dice"] for r in rows])
    dir_vals = np.array([r["direction_error_deg"] for r in rows if "direction_error_deg" in r
                          and not np.isnan(r["direction_error_deg"])])
    out = {
        "n": len(rows),
        "dice_mean": float(dice_vals.mean()),
        "dice_median": float(np.median(dice_vals)),
    }
    if dir_vals.size:
        out["direction_error_deg_mean"] = float(dir_vals.mean())
    return out


def main():
    parser = argparse.ArgumentParser(description="針對頸椎網格搜尋 segment_bone_component 參數")
    parser.add_argument("--data-dir", required=True)
    parser.add_argument("--top", type=int, default=10, help="列出網格搜尋 train 分數前幾名供檢視")
    args = parser.parse_args()
    data_dir = Path(args.data_dir)

    print("載入 train 案例...")
    train_loaded = []
    for case_id in TRAIN_CASES:
        ct, affine, spacing, items = load_case_labels(data_dir, case_id)
        train_loaded.append((case_id, ct, affine, spacing, items))
        print(f"  {case_id}: {len(items)} 個頸椎 label")

    print("載入 test（held-out）案例...")
    test_loaded = []
    for case_id in TEST_CASES:
        ct, affine, spacing, items = load_case_labels(data_dir, case_id)
        test_loaded.append((case_id, ct, affine, spacing, items))
        print(f"  {case_id}: {len(items)} 個頸椎 label")

    n_train = sum(len(x[4]) for x in train_loaded)
    n_test = sum(len(x[4]) for x in test_loaded)
    print(f"\ntrain 共 {n_train} 筆 label，test 共 {n_test} 筆 label\n")

    # baseline：現有腰椎／胸椎校準出來的預設值，套用在頸椎上的完整表現（含方向誤差、hd95）
    t0 = time.time()
    base_train = summarize(evaluate_full(train_loaded, DEFAULT_PARAMS))
    base_test = summarize(evaluate_full(test_loaded, DEFAULT_PARAMS))
    print("=== baseline（現有腰椎/胸椎參數 bone_hu=20, max_radius_mm=22.0, posterior_stretch=1.7） ===")
    print(f"train: dice_mean={base_train['dice_mean']:.4f}  direction_error_deg_mean={base_train['direction_error_deg_mean']:.2f}")
    print(f"test : dice_mean={base_test['dice_mean']:.4f}  direction_error_deg_mean={base_test['direction_error_deg_mean']:.2f}")
    print(f"(baseline train+test 完整指標耗時 {time.time()-t0:.1f}s)\n")

    grid = list(itertools.product(BONE_HU_GRID, MAX_RADIUS_GRID, POSTERIOR_STRETCH_GRID))
    print(f"第一階段（只算 dice，快速篩選）：{len(grid)} 組參數 x train {n_train} 筆\n")

    results = []
    t0 = time.time()
    for i, (bone_hu, max_radius_mm, posterior_stretch) in enumerate(grid):
        params = dict(bone_hu=bone_hu, max_radius_mm=max_radius_mm,
                       posterior_stretch=posterior_stretch, posterior_axis=1)
        rows = evaluate_dice_only(train_loaded, params)
        stats = summarize(rows)
        results.append((params, stats))
        if (i + 1) % 20 == 0 or i == len(grid) - 1:
            elapsed = time.time() - t0
            print(f"  [{i+1}/{len(grid)}] 已耗時 {elapsed:.1f}s，預估總耗時 {elapsed/(i+1)*len(grid):.1f}s")

    results.sort(key=lambda t: -t[1]["dice_mean"])
    print(f"\n=== 第一階段：train dice 最高的前 {args.top} 組（只看 dice，方向誤差留第二階段） ===")
    for params, stats in results[: args.top]:
        print(f"  bone_hu={params['bone_hu']:>4} max_radius_mm={params['max_radius_mm']:>5} "
              f"posterior_stretch={params['posterior_stretch']:>4}  train_dice={stats['dice_mean']:.4f}")

    print(f"\n第二階段（對前 {args.top} 組補算 hd95／方向誤差，供人工挑選最終參數）...")
    stage2 = []
    for params, dice_stats in results[: args.top]:
        full_rows = evaluate_full(train_loaded, params)
        full_stats = summarize(full_rows)
        stage2.append((params, full_stats))
        print(f"  bone_hu={params['bone_hu']:>4} max_radius_mm={params['max_radius_mm']:>5} "
              f"posterior_stretch={params['posterior_stretch']:>4}  "
              f"train_dice={full_stats['dice_mean']:.4f}  train_dir_err={full_stats['direction_error_deg_mean']:.2f}")

    best_params, best_train_stats = max(stage2, key=lambda t: t[1]["dice_mean"])
    print(f"\n=== 選定（train dice 最高者）：{best_params} ===")
    print(f"train: dice_mean={best_train_stats['dice_mean']:.4f}  direction_error_deg_mean={best_train_stats['direction_error_deg_mean']:.2f}")

    best_test_stats = summarize(evaluate_full(test_loaded, best_params))
    print(f"test  (held-out): dice_mean={best_test_stats['dice_mean']:.4f}  direction_error_deg_mean={best_test_stats['direction_error_deg_mean']:.2f}")

    print("\n=== 對照：baseline 在同一個 test 集上 ===")
    print(f"test  (held-out, baseline 參數): dice_mean={base_test['dice_mean']:.4f}  direction_error_deg_mean={base_test['direction_error_deg_mean']:.2f}")


if __name__ == "__main__":
    main()
