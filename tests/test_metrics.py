import numpy as np
import pytest

from src.metrics import angle_deg, dice, hd95


def test_dice_perfect_overlap():
    mask = np.zeros((10, 10, 10), dtype=bool)
    mask[2:6, 2:6, 2:6] = True
    # dice() 加了 1e-9 的 epsilon 避免除以零，完美重疊時會略小於 1.0。
    assert dice(mask, mask) == pytest.approx(1.0, abs=1e-6)


def test_dice_no_overlap():
    a = np.zeros((10, 10, 10), dtype=bool)
    a[0:2, 0:2, 0:2] = True
    b = np.zeros((10, 10, 10), dtype=bool)
    b[8:10, 8:10, 8:10] = True
    assert dice(a, b) < 1e-6


def test_dice_known_partial_overlap():
    # 兩個 4 體素的 1D 區間，重疊 2 個體素：dice = 2*2/(4+4) = 0.5
    a = np.zeros(10, dtype=bool)
    a[0:4] = True
    b = np.zeros(10, dtype=bool)
    b[2:6] = True
    assert abs(dice(a, b) - 0.5) < 1e-6


def test_hd95_identical_shapes_is_zero():
    mask = np.zeros((20, 20, 20), dtype=bool)
    mask[5:15, 5:15, 5:15] = True
    assert hd95(mask, mask, spacing=(1.0, 1.0, 1.0)) == 0.0


def test_hd95_shifted_cube_matches_shift_distance():
    a = np.zeros((30, 30, 30), dtype=bool)
    a[10:20, 10:20, 10:20] = True
    b = np.zeros((30, 30, 30), dtype=bool)
    b[10:20, 10:20, 15:25] = True  # 沿第三軸平移 5 個體素
    # 兩個同大小立方體平移 5 個體素，95th percentile 表面距離應落在 shift 附近
    # （不是精確等於 shift，因為表面上不同點到對方表面的最近距離不完全一致）。
    value = hd95(a, b, spacing=(1.0, 1.0, 1.0))
    assert 3.0 <= value <= 7.0


def test_angle_deg_parallel_is_zero():
    assert angle_deg(np.array([1.0, 0.0, 0.0]), np.array([2.0, 0.0, 0.0])) == 0.0


def test_angle_deg_opposite_is_180():
    assert abs(angle_deg(np.array([1.0, 0.0, 0.0]), np.array([-1.0, 0.0, 0.0])) - 180.0) < 1e-6


def test_angle_deg_perpendicular_is_90():
    assert abs(angle_deg(np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0])) - 90.0) < 1e-6
