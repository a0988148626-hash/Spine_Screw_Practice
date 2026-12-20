import numpy as np
import pytest

from tools.compare_methods_stats import bootstrap_diff_ci, holm_bonferroni, region_of


def test_region_of_boundaries():
    assert region_of(1) == "頸椎 C1-C7"
    assert region_of(7) == "頸椎 C1-C7"
    assert region_of(8) == "胸椎 T1-T12"
    assert region_of(19) == "胸椎 T1-T12"
    assert region_of(20) == "腰椎 L1-L6"
    assert region_of(25) == "腰椎 L1-L6"
    assert region_of(0) == "其他（非標準椎體標籤）"
    assert region_of(26) == "其他（非標準椎體標籤）"


def test_holm_bonferroni_is_monotone_and_at_least_as_large_as_raw():
    pvals = [0.001, 0.01, 0.02, 0.04, 0.5]
    adjusted = holm_bonferroni(pvals)
    # Holm 校正後的 p 值永遠不會比原始 p 值小。
    assert all(a >= p for a, p in zip(adjusted, pvals))
    # 依原始 p 值排序後，校正後的 p 值必須單調不減（Holm 的單調性保證）。
    order = np.argsort(pvals)
    sorted_adjusted = np.array(adjusted)[order]
    assert all(sorted_adjusted[i] <= sorted_adjusted[i + 1] for i in range(len(sorted_adjusted) - 1))


def test_holm_bonferroni_known_values():
    # n=3，最小 p 值 0.01 的校正結果 = 3*0.01 = 0.03（Holm 第一步跟 Bonferroni 相同）。
    adjusted = holm_bonferroni([0.01, 0.2, 0.3])
    assert adjusted[0] == pytest.approx(0.03)


def test_bootstrap_diff_ci_collapses_for_constant_difference():
    # 每個 case 的差值都一樣時，不管怎麼重抽，mean/median 的 CI 都應該等於這個常數。
    diff = np.array([2.5, 2.5, 2.5, 2.5, 2.5, 2.5])
    case_ids = np.array(["a", "a", "b", "b", "c", "c"])
    mean_ci, median_ci = bootstrap_diff_ci(diff, case_ids, n_boot=200, seed=0)
    assert mean_ci[0] == pytest.approx(2.5)
    assert mean_ci[1] == pytest.approx(2.5)
    assert median_ci[0] == pytest.approx(2.5)
    assert median_ci[1] == pytest.approx(2.5)
