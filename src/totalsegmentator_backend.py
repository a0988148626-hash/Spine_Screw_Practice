"""
用 TotalSegmentator（已發表、本身是 nnU-Net 訓練出來、支援 CPU 推論的預訓練模型）
取代 src/segment.py 的 HU+橢球近似，當作 batch_run.py 的預設分割 backbone。

為什麼：tools/evaluate_totalsegmentator*.py 的對照實驗證實換掉分割方法是目前
最高槓桿的單一改動——整體 dice 0.560→0.833、進針點誤差 17.1→6.7mm、方向誤差
6.8°→1.5°（完整數字見 README「用 TotalSegmentator 驗證『換掉分割方法』的改善
空間」一節）。這個模組把那個對照實驗的作法正式接進 batch_run.py，而不是只留在
比較腳本裡。

這是一個誠實的取捨，不是單純的升級：這個專案一直強調「自己動手寫每個環節來
理解」，接上一個外部預訓練模型會改變這個教學性質，而且多了額外依賴
（torch／totalsegmentator，約 2GB，見 requirements.txt）、需要網路下載模型權重
（第一次執行時）、在沒有 GPU 的機器上一個案例約 20-30 秒（--fast 模式）。想要
原本「純 numpy/scipy 自己寫」的版本，用 batch_run.py 的 --backend own 切回去，
見 src/segment.py。
"""

import subprocess
from pathlib import Path

import nibabel as nib
import numpy as np

# TotalSegmentator 'total' 任務的類別編號 -> VerSe 標籤編號（見 totalseg_info -cl -ta total）。
# VerSe 1-7=C1-C7、8-19=T1-T12、20-24=L1-L5；TotalSegmentator 沒有 VerSe 偶爾出現的
# L6（label 25）或骶骨以外的對應類別，這些標籤會退回 src/segment.py 的 HU+橢球法
# （見 src/pipeline.py 的 segment_case 如何使用這個對照表）。
TS_TO_VERSE_LABEL = {
    50: 1, 49: 2, 48: 3, 47: 4, 46: 5, 45: 6, 44: 7,          # C1-C7
    43: 8, 42: 9, 41: 10, 40: 11, 39: 12, 38: 13, 37: 14,     # T1-T7
    36: 15, 35: 16, 34: 17, 33: 18, 32: 19,                   # T8-T12
    31: 20, 30: 21, 29: 22, 28: 23, 27: 24,                   # L1-L5
}
VERSE_TO_TS_LABEL = {v: k for k, v in TS_TO_VERSE_LABEL.items()}


def run_totalsegmentator(ct_path, out_nifti):
    """對整個 CT 跑一次 TotalSegmentator 'total' 任務（--fast，CPU 可行），
    輸出多標籤 nifti。失敗時讓 subprocess.CalledProcessError 往外傳，呼叫端
    決定要不要退回 own 方法。"""
    subprocess.run(
        ["TotalSegmentator", "-i", str(ct_path), "-o", str(out_nifti),
         "--fast", "-ml", "-ta", "total", "-q"],
        check=True,
    )


def load_totalsegmentator_masks(out_nifti, expected_shape):
    """載入 run_totalsegmentator() 的輸出，重新取向成 RAS canonical（跟
    src/io_utils.load_pair 一致），回傳 {verse_label: pred_mask}。形狀跟
    expected_shape（GT 的形狀）不一致時回傳空字典，讓呼叫端整個案例退回
    own 方法，而不是硬套用錯誤對齊的遮罩。"""
    img = nib.as_closest_canonical(nib.load(str(out_nifti)))
    data = np.asanyarray(img.dataobj).astype(np.int32)
    if data.shape != expected_shape:
        return {}
    masks = {}
    for ts_label, verse_label in TS_TO_VERSE_LABEL.items():
        mask = data == ts_label
        if mask.any():
            masks[verse_label] = mask
    return masks
