"""
產生合成（非真實病患）的測試案例，用來驗證 run_pipeline.py / batch_run.py 能否跑通。

因為 VerSe 真實資料需要在 grand-challenge.org 註冊並同意授權條款才能下載，
目前尚未取得真實資料，所以先用幾何形狀模擬「椎體」：
- CT：背景為軟組織 HU，中間放一個橢球當作椎體骨骼，邊界用高斯模糊模擬部分體積效應
  （真實 CT 骨骼邊界不是硬邊界，而是漸變），再疊加高斯雜訊
- 標註（seg）：與橢球同形狀（模糊、加雜訊前的硬邊界），標籤值設為 20（對應 run_pipeline.py 預設的腰椎標籤）

每個案例的骨骼 HU 會在一個範圍內隨機，模擬不同案例的骨質密度差異（類似骨質疏鬆讓骨骼 HU
偏低、更接近 segment.py 裡 bone_hu=150 的門檻），讓 segment_bone_component 的分割品質
在案例之間真的有落差，而不是每次都幾乎完美重現標註。

支援一次產生多個案例，用來測試 batch_run.py 的多案例統計（mean／std／分位數）與
plot_report.py 的直方圖／Bland–Altman 圖。不是醫學上準確的脊椎形狀，數值沒有臨床意義。
"""

import argparse
from pathlib import Path

import nibabel as nib
import numpy as np
from scipy import ndimage


def make_one_case(case_id, out_dir: Path, shape=(80, 80, 100), spacing=(1.0, 1.0, 1.0),
                   radius_scale=1.0, bone_hu=500.0, background_hu=40.0,
                   blur_sigma=1.2, noise_std=0.0, rng=None):
    rng = rng if rng is not None else np.random.default_rng()

    center = np.array([shape[0] / 2, shape[1] / 2, shape[2] / 2])
    radii = np.array([shape[0] * 0.28, shape[1] * 0.22, shape[2] * 0.35]) * radius_scale

    ii, jj, kk = np.meshgrid(
        np.arange(shape[0]), np.arange(shape[1]), np.arange(shape[2]), indexing="ij"
    )
    grid = np.stack([ii, jj, kk], axis=-1).astype(np.float32)
    normalized = (grid - center) / radii
    ellipsoid = (normalized**2).sum(axis=-1) <= 1.0

    ct = np.full(shape, fill_value=background_hu, dtype=np.float32)
    ct[ellipsoid] = bone_hu

    if blur_sigma > 0:
        ct = ndimage.gaussian_filter(ct, sigma=blur_sigma)  # 模擬部分體積效應（邊界漸變）
    if noise_std > 0:
        ct = ct + rng.normal(0.0, noise_std, size=ct.shape).astype(np.float32)

    seg = np.zeros(shape, dtype=np.int32)
    seg[ellipsoid] = 20  # 對應 run_pipeline.py 預設 --label 20（腰椎）；標註保持硬邊界（視為人工標註的 ground truth）

    affine = np.diag(list(spacing) + [1.0]).astype(np.float32)

    nib.save(nib.Nifti1Image(ct.astype(np.float32), affine), str(out_dir / f"{case_id}_ct.nii.gz"))
    nib.save(nib.Nifti1Image(seg, affine), str(out_dir / f"{case_id}_seg-vert_msk.nii.gz"))


def main():
    parser = argparse.ArgumentParser(description="產生合成測試用 CT/標註 NIfTI（可一次產生多案例）")
    parser.add_argument("--out", default="data/synthetic", help="輸出資料夾")
    parser.add_argument("--n-cases", type=int, default=1, help="要產生的案例數")
    parser.add_argument("--noise-std", type=float, default=0.0, help="CT 加入的高斯雜訊標準差（HU）")
    parser.add_argument("--blur-sigma", type=float, default=1.2, help="邊界高斯模糊的 sigma（體素），模擬部分體積效應；0 表示不模糊")
    parser.add_argument(
        "--bone-hu-range",
        default="500,500",
        help="骨骼 HU 隨機範圍，逗號分隔 min,max；例如 300,500 模擬不同案例的骨質密度差異（越接近 segment.py 的 bone_hu=150 門檻，分割越容易出錯）",
    )
    parser.add_argument("--seed", type=int, default=0, help="隨機種子，確保可重現")
    args = parser.parse_args()

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(args.seed)

    bone_hu_min, bone_hu_max = (float(x) for x in args.bone_hu_range.split(","))

    for i in range(1, args.n_cases + 1):
        case_id = f"synthetic{i:02d}"
        radius_scale = float(rng.uniform(0.85, 1.15))
        bone_hu = float(rng.uniform(bone_hu_min, bone_hu_max))
        make_one_case(
            case_id, out_dir,
            radius_scale=radius_scale, bone_hu=bone_hu,
            blur_sigma=args.blur_sigma, noise_std=args.noise_std, rng=rng,
        )
        print(f"已輸出 {case_id}（radius_scale={radius_scale:.3f}, bone_hu={bone_hu:.1f}）")

    print(f"\n共產生 {args.n_cases} 個合成案例於：{out_dir}")


if __name__ == "__main__":
    main()
