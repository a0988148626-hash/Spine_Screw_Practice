import numpy as np

from src.segment import CERVICAL_LABELS, params_for_label, seed_from_mask


def test_seed_from_mask_is_inside_mask_and_near_centroid():
    mask = np.zeros((20, 20, 20), dtype=bool)
    mask[5:15, 5:15, 5:15] = True
    seed = seed_from_mask(mask)
    assert mask[seed]
    centroid = np.argwhere(mask).mean(axis=0)
    assert np.linalg.norm(np.array(seed) - centroid) < 3.0


def test_params_for_label_uses_cervical_params_for_c1_c7():
    for label in CERVICAL_LABELS:
        params = params_for_label(label)
        assert params["bone_hu"] == 80
        assert params["max_radius_mm"] == 18.0


def test_params_for_label_uses_default_params_outside_cervical_range():
    for label in (8, 15, 20, 25):
        params = params_for_label(label)
        assert params["bone_hu"] == 20
        assert params["max_radius_mm"] == 22.0
