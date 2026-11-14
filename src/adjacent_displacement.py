"""
相鄰椎體相對位移量測（脊椎滑脫 spondylolisthesis 判讀練習，教學用幾何近似）。

臨床上常用 Meyerding 分級法量化脊椎滑脫：以下位椎體上終板的前後徑（AP diameter）為
分母，計算上位椎體後緣相對下位椎體後緣在前後方向（矢狀面，世界座標 Y 軸）的位移量占比：
    Grade I   : 0%–25%
    Grade II  : 25%–50%
    Grade III : 50%–75%
    Grade IV  : 75%–100%
    超過 100% : spondyloptosis（脊椎脫離）

這裡的「後緣」直接重用 src/plan.py 的 posterior_surface_point（中段高度附近、
最靠後方＝Y 最小的表面點），跟 plan_screw 的進針點是同一套邏輯；「AP 徑」則用
該椎體遮罩在 Y 軸方向的最大範圍（世界座標 max - min）粗略估計，不是真正的上終板
前後徑，詳細可信度評估見 README。
"""

import numpy as np

from src.plan import posterior_surface_point, voxels_to_mm

MEYERDING_THRESHOLDS = [(25.0, "I"), (50.0, "II"), (75.0, "III"), (100.0, "IV")]


def vertebra_posterior_y(mask, affine, slab_mm=5.0):
    """該椎體後緣（最後方表面點，中段高度附近）在世界座標 Y 軸的位置（mm）。"""
    return float(posterior_surface_point(mask, affine, slab_mm=slab_mm)[1])


def ap_diameter_mm(mask, affine):
    """該椎體遮罩在 Y 軸（前後方向）方向的最大範圍，粗略估計 AP 徑（mm）。"""
    pts_y = voxels_to_mm(np.argwhere(mask), affine)[:, 1]
    return float(pts_y.max() - pts_y.min())


def meyerding_grade(slip_percent):
    """依 Meyerding 分級規則，依滑脫百分比（已取絕對值）分類。"""
    for threshold, grade in MEYERDING_THRESHOLDS:
        if slip_percent <= threshold:
            return grade
    return "spondyloptosis"


def adjacent_displacement(mask_upper, mask_lower, affine, slab_mm=5.0):
    """量測一對相鄰椎體（上位、下位）的前後向相對位移與 Meyerding 分級。

    mask_upper／mask_lower 可以是 GT 遮罩，也可以是預測遮罩——函式本身不關心
    來源，GT 與 Pred 用同一套計算才能比較兩者的一致性（風格對應 src/pipeline.py
    的 run_case：同一套流程同時吃 GT 與 Pred）。

    位移量定義為「上位椎體後緣 Y − 下位椎體後緣 Y」：世界座標 Y 軸正方向＝前方，
    所以正值代表上位椎體相對前滑（anterolisthesis，臨床常見方向），負值代表
    上位椎體相對後滑（retrolisthesis）。Meyerding 分級用的百分比取位移量絕對值。
    """
    upper_y = vertebra_posterior_y(mask_upper, affine, slab_mm=slab_mm)
    lower_y = vertebra_posterior_y(mask_lower, affine, slab_mm=slab_mm)
    displacement_mm = upper_y - lower_y

    ap_mm = ap_diameter_mm(mask_lower, affine)
    slip_percent = abs(displacement_mm) / ap_mm * 100.0 if ap_mm > 0 else float("nan")

    return {
        "upper_posterior_y_mm": round(upper_y, 2),
        "lower_posterior_y_mm": round(lower_y, 2),
        "displacement_mm": round(displacement_mm, 2),
        "ap_diameter_mm": round(ap_mm, 2),
        "slip_percent": round(slip_percent, 2),
        "grade": meyerding_grade(slip_percent),
    }
