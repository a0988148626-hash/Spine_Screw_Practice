import numpy as np
from scipy import ndimage


def dice(a, b):
    inter = np.logical_and(a, b).sum()
    return float(2 * inter / (a.sum() + b.sum() + 1e-9))


def hd95(a, b, spacing):
    """對稱 95% Hausdorff 距離，單位 mm。"""
    surf_a = a & ~ndimage.binary_erosion(a)
    surf_b = b & ~ndimage.binary_erosion(b)

    dt_to_b = ndimage.distance_transform_edt(~surf_b, sampling=spacing)
    dt_to_a = ndimage.distance_transform_edt(~surf_a, sampling=spacing)

    distances = np.concatenate([dt_to_b[surf_a], dt_to_a[surf_b]])
    return float(np.percentile(distances, 95))


def angle_deg(u, v):
    cos = np.dot(u, v) / (np.linalg.norm(u) * np.linalg.norm(v))
    return float(np.degrees(np.arccos(np.clip(cos, -1.0, 1.0))))
