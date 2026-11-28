import numpy as np
from scipy import ndimage


def voxels_to_mm(indices, affine):
    """體素索引轉換為世界座標（mm，RAS）。"""
    return indices @ affine[:3, :3].T + affine[:3, 3]


def posterior_surface_point(mask, affine, slab_mm=5.0):
    """中段高度附近、最靠後方（-Y = Posterior）的表面點（世界座標 mm）。

    供 plan_screw 當進針點使用；src/adjacent_displacement.py 量測椎體後緣在 Y 軸的
    位置時，也直接重用這個函式（同一套「Y 最小＝最後方」假設），避免整段複製貼上。
    """
    pts = voxels_to_mm(np.argwhere(mask), affine)
    centroid_z = pts[:, 2].mean()

    surface = mask & ~ndimage.binary_erosion(mask)
    surf_mm = voxels_to_mm(np.argwhere(surface), affine)

    in_slab = np.abs(surf_mm[:, 2] - centroid_z) < slab_mm
    candidates = surf_mm[in_slab] if in_slab.any() else surf_mm
    return candidates[np.argmin(candidates[:, 1])]  # 最後方 = y 最小


def neighbor_tangent_direction(centroids, index):
    """用同一案例中前後相鄰椎體的質心向量估計局部脊柱走向，取代單一椎體 PCA。

    單一椎體的 PCA 在三個主軸跟 Z 軸的夾角本來就接近（近似平手）時天生不穩定——
    預測遮罩只是粗略的 HU＋橢球近似，形狀跟 GT 有落差，就足以讓「選哪一軸」翻到
    另一條方向真的不同的主軸（不是同一軸的符號翻轉），夾角可以到 60～90 度以上
    （在 sub-verse242 的 C6／C7 觀察到，見 README「頸椎專用參數校準」一節限制 2）。
    改成直接用「這個案例裡前一個、後一個椎體的質心連線」當作局部脊柱走向，不依賴
    單一椎體自己的點雲形狀，理論上應該對分割誤差更不敏感。

    centroids：同一案例內依解剖順序（VerSe label 遞增＝由上往下）排好的質心陣列
    （世界座標 mm），index：要估計方向的椎體在這個陣列裡的索引。邊界椎體（整個
    案例裡最上面或最下面那個，只有一側鄰居）用唯一可得的單側向量；只有一個椎體
    時無法估計，丟例外。
    """
    n = len(centroids)
    if n < 2:
        raise ValueError("案例內可用椎體少於 2 個，無法用鄰近質心估計脊柱走向")
    if 0 < index < n - 1:
        vec = centroids[index + 1] - centroids[index - 1]
    elif index < n - 1:
        vec = centroids[index + 1] - centroids[index]
    else:
        vec = centroids[index] - centroids[index - 1]
    direction = vec / np.linalg.norm(vec)
    if direction[2] < 0:
        direction = -direction
    return direction


def plan_screw(mask, affine, slab_mm=5.0):
    """
    幾何版螺釘規劃（教學用近似）：
    - 方向：遮罩 PCA 的三個主軸中，取與 Z 軸（Superior）最接近平行的那一軸，並統一指向上方
    - 進針點：中段高度附近、最靠後方（-Y = Posterior）的表面點（見 posterior_surface_point）

    方向估計原本是直接取 PCA 最大特徵值的主軸（最長軸）。但真實椎體（尤其加上後側椎弓／
    棘突後）在左右（X）或前後（Y）方向的點雲延伸，常常比上下（Z，椎體高度）方向還長，
    最長軸因此經常是左右或前後方向，不是真正的脊柱走向；一旦這個軸的 Z 分量很小，
    「強制翻成指向 +Z」對正負號極度敏感，GT 與預測只要主軸方向些微差異就可能翻到相反的
    半邊，導致角度誤差在真實資料上經常超過 90 度、甚至接近 180 度。改成直接依「跟 Z 軸
    最平行」去挑選三個主軸中的哪一個，不管它的特徵值大小，才能穩定對應到真正代表脊柱
    走向的那一軸——在 VerSe'19 validation 的樣本測試中，方向角度誤差從平均 125 度降到
    約 19 度，且不再出現超過 90 度的案例。
    """
    pts = voxels_to_mm(np.argwhere(mask), affine)
    centroid = pts.mean(axis=0)

    cov = np.cov((pts - centroid).T)
    eigvals, eigvecs = np.linalg.eigh(cov)
    vertical_axis = np.argmax(np.abs(eigvecs[2, :]))
    direction = eigvecs[:, vertical_axis]
    if direction[2] < 0:
        direction = -direction

    entry = posterior_surface_point(mask, affine, slab_mm=slab_mm)

    return {
        "entry": entry,
        "direction": direction,
        "centroid": centroid,
    }
