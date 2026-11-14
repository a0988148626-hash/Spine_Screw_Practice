import nibabel as nib
import numpy as np


def load_pair(ct_path, seg_path):
    """讀取 CT 與標註，統一轉成 RAS 方向，並確認形狀一致。"""
    ct_img = nib.as_closest_canonical(nib.load(str(ct_path)))
    seg_img = nib.as_closest_canonical(nib.load(str(seg_path)))

    ct = np.asanyarray(ct_img.dataobj).astype(np.float32)
    seg = np.asanyarray(seg_img.dataobj).astype(np.int32)

    if ct.shape != seg.shape:
        raise ValueError(f"CT 與標註形狀不一致：{ct.shape} vs {seg.shape}")

    spacing = np.array(ct_img.header.get_zooms()[:3], dtype=float)
    return ct, seg, ct_img.affine, spacing
