import numpy as np

from src.plan import neighbor_tangent_direction, plan_screw, voxels_to_mm


def test_voxels_to_mm_identity_affine_with_translation():
    affine = np.eye(4)
    affine[:3, 3] = [10.0, -5.0, 2.0]
    indices = np.array([[0, 0, 0], [1, 2, 3]])
    mm = voxels_to_mm(indices, affine)
    expected = np.array([[10.0, -5.0, 2.0], [11.0, -3.0, 5.0]])
    assert np.allclose(mm, expected)


def _ellipsoid_mask(shape=(40, 40, 60), radii=(10, 10, 20)):
    center = np.array(shape) / 2
    ii, jj, kk = np.meshgrid(*(np.arange(s) for s in shape), indexing="ij")
    grid = np.stack([ii, jj, kk], axis=-1).astype(np.float64)
    normalized = (grid - center) / np.array(radii)
    return (normalized**2).sum(axis=-1) <= 1.0


def test_plan_screw_direction_points_along_long_axis():
    # 長軸沿第三個體素軸（近似 Z/Superior），identity spacing，所以世界座標跟體素
    # 索引同方向：方向估計應該接近 (0,0,±1)。
    mask = _ellipsoid_mask()
    affine = np.eye(4)
    result = plan_screw(mask, affine)
    direction = result["direction"] / np.linalg.norm(result["direction"])
    assert abs(abs(direction[2]) - 1.0) < 0.15  # 跟 Z 軸的夾角很小


def test_plan_screw_entry_point_lies_near_mask_surface():
    mask = _ellipsoid_mask()
    affine = np.eye(4)
    result = plan_screw(mask, affine)
    entry = result["entry"]
    # 進針點應落在遮罩的世界座標邊界盒範圍內（允許 identity affine 下跟體素索引
    # 直接比較）。
    coords = np.argwhere(mask)
    assert (coords.min(axis=0) - 1 <= entry).all()
    assert (entry <= coords.max(axis=0) + 1).all()


def test_neighbor_tangent_direction_recovers_collinear_axis():
    # 三個沿 Z 軸等距排列的質心，中間那個的切線方向應該精確沿 Z 軸。
    centroids = [
        np.array([0.0, 0.0, 0.0]),
        np.array([0.0, 0.0, 10.0]),
        np.array([0.0, 0.0, 20.0]),
    ]
    direction = neighbor_tangent_direction(centroids, 1)
    normalized = direction / np.linalg.norm(direction)
    assert np.allclose(np.abs(normalized), [0.0, 0.0, 1.0], atol=1e-6)
