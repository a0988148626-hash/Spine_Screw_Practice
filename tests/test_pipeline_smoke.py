"""端對端 smoke test：用合成資料（不是真實病患）驗證整條 pipeline（讀檔 -> 分割
-> 規劃 -> 評估）在 `--backend own`（純 numpy/scipy，不需要 TotalSegmentator／
網路）下真的能跑通、產生合理數值，而不是只測試個別函式。這類測試也正是 JOSS
審稿人被期待要做的事——實際把軟體跑起來驗證核心功能。"""

import numpy as np

from src.pipeline import run_case_all_labels
from tools.make_synthetic_case import make_one_case


def test_own_backend_recovers_synthetic_ellipsoid(tmp_path):
    rng = np.random.default_rng(0)
    make_one_case(
        "synthetic_smoke", tmp_path,
        shape=(60, 60, 80), radius_scale=1.0, bone_hu=500.0,
        blur_sigma=1.2, noise_std=5.0, rng=rng,
    )
    ct_path = tmp_path / "synthetic_smoke_ct.nii.gz"
    seg_path = tmp_path / "synthetic_smoke_seg-vert_msk.nii.gz"

    results = run_case_all_labels(str(ct_path), str(seg_path), save_outputs=False, backend="own")

    assert len(results) == 1
    result = results[0]
    assert result["label"] == 20
    # own 方法是純幾何近似，不期待完美重現，但在這種乾淨的合成橢球上應該能大致
    # 貼合標註（這個門檻遠低於真實資料上的表現，純粹是「有沒有跑壞掉」的檢查）。
    assert result["dice"] > 0.5
    assert np.isfinite(result["entry_error_mm"])
    assert np.isfinite(result["direction_error_deg"])
    assert result["entry_error_mm"] >= 0
    assert 0 <= result["direction_error_deg"] <= 180
