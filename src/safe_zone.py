"""
螺釘軌跡安全角度對照（文獻）。

現有 `plan_screw` 的 `direction`（椎體自己的頭尾走向）跟文獻裡定義的「橫切角
transverse angle／矢狀角 sagittal angle」不是同一個幾何量：文獻量的是「進針點→
椎弓根→椎體」這條軌跡跟身體前後軸（A-P 軸）的夾角，軌跡大致是後→前方向；而
`direction` 是整節椎體的上下走向，兩者方向大致互相垂直，直接拿 `direction` 去跟
文獻的安全角度範圍比對，問的其實是錯的問題（見 README「螺釘軌跡安全角度對照」
一節的完整說明）。

這裡改用 `entry`（plan_screw 既有的進針點，後方表面最突出點）到 `centroid`（椎體
質心）的連線，當作「教學用」的螺釘軌跡近似——方向大致後→前，跟文獻定義的軌跡
是同一類幾何量，可以合理地跟文獻角度範圍比較。這仍是粗略近似（真正的椎弓根軌跡
跟「進針點到整節椎體質心」這條線不完全相同，尤其椎體質心沒有特別對齊椎弓根的
中心線），不是取代 `direction`／`direction_error_deg` 這個既有指標，兩者回答
不同的問題，沒有關係。
"""

import numpy as np

# 來源與信心標註見 README「螺釘軌跡安全角度對照（文獻）」一節。數值為近似範圍，
# 不同論文的参考線定義不完全一致，沒有單一公認的「正確答案」。
# 橫切角（transverse angle，軸切面上跟前後正中線的夾角，度）：
TRANSVERSE_RANGE_DEG = {
    # VerSe label 1-2 = C1/C2：臨床上極少用椎弓根螺釘（C1 多用側塊螺釘、C2 多用
    # 椎板/椎弓根混合術式），沒有對應的「椎弓根橫切角」文獻可查，標記為不適用。
    1: None, 2: None,
    # C3-C7（label 3-7）：頸椎椎弓根形態學研究，C3-C6 約 40-50°，C7 略小約 30-40°
    3: (40, 50), 4: (40, 50), 5: (40, 50), 6: (40, 50), 7: (30, 40),
    # T1-T12（label 8-19）：T1、T12 有直接文獻錨點（T1≈26.5-30.4°，T12≈8.1°），
    # T2-T11（label 9-18）用兩端線性內插——文獻沒有查到逐節公開數值，內插值
    # 是本專案自己的近似，不是直接量測或引用值，信心較低。
    8: (24, 32), 9: (22, 30), 10: (20, 28), 11: (18, 26), 12: (16, 24),
    13: (14, 22), 14: (13, 20), 15: (11, 18), 16: (10, 16), 17: (9, 14),
    18: (8, 13), 19: (6, 10),
    # L1-L5（label 20-24）：來源包含專利文件與屍體研究，數值範圍一致性較差，
    # 信心比頸椎、胸椎低。
    20: (0, 15), 21: (5, 20), 22: (10, 25), 23: (10, 30), 24: (10, 35),
}

# 矢狀角方向預期（頭側傾=+1／尾側傾=-1／不強制檢查=None）。文獻對逐節精確角度值
# 的報告比橫切角更少、更不一致，這裡只檢查方向（頭側 vs 尾側），不檢查具體度數。
SAGITTAL_EXPECTED_SIGN = {
    1: None, 2: None,
    3: 1, 4: 1, 5: 1,          # C3-C5：頭側傾
    6: -1, 7: -1,              # C6-C7：尾側傾
    **{label: 1 for label in range(8, 23)},   # T1-T12、L1-L3：頭側傾
    23: None,                  # L4：文獻描述為過渡區，不強制方向
    24: -1,                    # L5：尾側傾
}


def screw_trajectory_angles(entry, centroid):
    """從進針點到椎體質心的向量，拆成橫切角、矢狀角（世界座標 mm，RAS：
    X=Right+，Y=Anterior+，Z=Superior+）。

    橫切角：向量投影到 XY（軸切）平面後，跟 +Y（前後正中線）夾角的絕對值
    （不分左右pedicle，只看醫學上通常報告的「內聚角度大小」）。
    矢狀角：向量投影到 YZ（矢狀）平面後，跟 +Y 夾角，帶正負號（正＝頭側傾，
    負＝尾側傾），對應文獻「相對終板水平線的頭尾傾角」。
    """
    v = np.asarray(centroid, dtype=np.float64) - np.asarray(entry, dtype=np.float64)
    transverse_deg = float(np.degrees(np.arctan2(abs(v[0]), v[1])))
    sagittal_deg = float(np.degrees(np.arctan2(v[2], v[1])))
    return transverse_deg, sagittal_deg


def in_transverse_range(label, angle_deg):
    rng = TRANSVERSE_RANGE_DEG.get(label)
    if rng is None:
        return None
    lo, hi = rng
    return lo <= angle_deg <= hi


def sagittal_sign_matches(label, angle_deg):
    expected = SAGITTAL_EXPECTED_SIGN.get(label)
    if expected is None:
        return None
    if angle_deg == 0:
        return False
    return (angle_deg > 0) == (expected > 0)
