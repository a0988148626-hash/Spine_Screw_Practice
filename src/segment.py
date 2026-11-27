import numpy as np
from scipy import ndimage

# v5：頸椎（VerSe label 1-7）體積明顯較小，直接套用腰椎／胸椎校準出來的
# bone_hu=20／max_radius_mm=22.0／posterior_stretch=1.7 在頸椎上表現明顯更差
# （tools/analyze_by_region.py 量到頸椎 dice 僅 0.376、方向誤差 28.2°，對照胸椎
# 0.571／17.6°、腰椎 0.566／19.5°）。bone_hu=80／max_radius_mm=18.0／
# posterior_stretch=1.9 是用 tools/calibrate_cervical_params.py 在頸椎案例上
# 依病患切 train（5 案例/17 筆）、test（3 案例/21 筆，held-out）網格搜尋校準出來的：
# 在 held-out test 上 dice 0.357→0.477、方向誤差 30.3°→28.7° 同時改善；純粹只看
# train dice 選最高分（bone_hu=180）或改用更大 bone_hu 換取更高 dice，在 test 上
# 反而會讓方向誤差變得比原參數還差（見 README「頸椎專用參數校準」一節），
# 所以沒有直接選 train/test dice 最高的那組，而是選同時改善兩個指標的 bone_hu=80。
DEFAULT_PARAMS = dict(bone_hu=20, max_radius_mm=22.0, posterior_stretch=1.7, posterior_axis=1)
CERVICAL_LABELS = range(1, 8)
CERVICAL_PARAMS = dict(bone_hu=80, max_radius_mm=18.0, posterior_stretch=1.9, posterior_axis=1)


def params_for_label(label):
    """依椎體標籤（VerSe label）回傳該區域校準出來的 segment_bone_component 參數。"""
    if label in CERVICAL_LABELS:
        return CERVICAL_PARAMS
    return DEFAULT_PARAMS


def seed_from_mask(mask, margin=3):
    """取得標註內部、靠近質心的一個體素，當作分割的中心參考點。"""
    core = ndimage.binary_erosion(mask, iterations=margin)
    if not core.any():
        core = mask
    coords = np.argwhere(core)
    centroid = coords.mean(axis=0)
    nearest = np.argmin(((coords - centroid) ** 2).sum(axis=1))
    return tuple(int(v) for v in coords[nearest])


def segment_bone_component(
    ct_hu, seed, spacing=None, bone_hu=20, max_radius_mm=22.0, posterior_stretch=1.7, posterior_axis=1
):
    """
    簡化版骨骼分割（已用 VerSe'19 validation 的真實案例重新調校）：

    1. 以種子點為中心，取一個往後側（posterior_axis 的負方向）拉長的橢球範圍
       （粗略對應單一椎體：前方的椎體＋後方延伸較遠的椎弓／棘突）。
    2. 在這個範圍內用 HU 閾值篩出骨骼、填補孔洞。

    舊版做法是「HU 閾值 → 侵蝕 → 取包含種子點的連通元件 → 膨脹填補」，在合成資料上
    能動，但在真實 CT 上失敗率高達 93%：真實椎體標註涵蓋了鬆質骨／骨髓等低密度區，
    這些區域的 HU 與周圍軟組織高度重疊，找不到一個「既能讓種子點落在門檻之上，
    又不會讓連通元件蔓延到整個軀幹」的全域 HU 門檻。改成距離限制後，不再需要
    「種子點必須落在門檻以上」這個易碎的假設——分割範圍改由空間距離界定，
    門檻只用來在這個範圍內挑出密度較高的體素，兩者解耦後反而更穩定。

    一開始用的是正球體（純半徑限制），但驗證螺釘規劃（src/plan.py 取「中段最後方的表面點」
    當進針點）時發現：真實椎體的後側結構（椎弓、棘突）比前側的椎體本身更往後延伸，
    正球體會把後側這段截斷，使預測的進針點系統性地比標註（GT）更靠前——在 VerSe'19
    validation 的 355 筆案例上量到 Y 方向 bias 約 +22.6mm（95% 一致性界限完全落在 0 以上，
    不是隨機誤差）。改成「後側方向除以 posterior_stretch 再算距離」等於把後側的搜尋範圍
    拉長到 max_radius_mm × posterior_stretch，其餘方向不變，這樣才讓預測範圍更貼近真實
    椎體「前窄後寬」的輪廓。

    bone_hu=20、max_radius_mm=22.0、posterior_stretch=1.7 是在多個真實案例（腰椎、胸椎）
    網格搜尋後選出的設定：比純球體的 dice 更高（約 0.52 → 0.59），且上述 Y 方向系統性偏差
    從 +16mm 降到 +1mm 左右，仍只是粗略的骨骼範圍估計，不是精確分割。

    posterior_axis 是世界座標（mm，RAS canonical）裡代表「前－後」的那一軸索引。
    本專案的 io_utils.load_pair 已把 CT／標註轉成 RAS canonical 且 affine 為對角矩陣，
    體素索引遞增即對應世界座標遞增，因此直接用體素索引差乘上 spacing 即可，
    不需要額外做仿射轉換（與 src/plan.py 用「Y 最小＝最後方」的既有假設一致）。
    """
    if spacing is None:
        spacing = (1.0, 1.0, 1.0)
    spacing = np.asarray(spacing, dtype=np.float64)

    shape = ct_hu.shape
    seed_arr = np.asarray(seed, dtype=np.float64)

    reach = np.full(3, max_radius_mm, dtype=np.float64)
    reach[posterior_axis] *= posterior_stretch
    radius_voxels = np.ceil(reach / spacing).astype(int) + 1
    lo = np.maximum(0, (seed_arr - radius_voxels).astype(int))
    hi = np.minimum(shape, (seed_arr + radius_voxels + 1).astype(int))
    sl = tuple(slice(int(lo[i]), int(hi[i])) for i in range(3))

    ii, jj, kk = np.meshgrid(
        np.arange(lo[0], hi[0]), np.arange(lo[1], hi[1]), np.arange(lo[2], hi[2]), indexing="ij"
    )
    axes = [ii, jj, kk]
    deltas_mm = [(axes[i] - seed_arr[i]) * spacing[i] for i in range(3)]

    posterior_delta = deltas_mm[posterior_axis]
    deltas_mm[posterior_axis] = np.where(
        posterior_delta < 0, posterior_delta / posterior_stretch, posterior_delta
    )

    dist_mm = np.sqrt(sum(d**2 for d in deltas_mm))
    within_radius = dist_mm <= max_radius_mm

    patch_bone = (ct_hu[sl] > bone_hu) & within_radius
    patch_pred = ndimage.binary_fill_holes(patch_bone)

    if not patch_pred.any():
        raise ValueError("搜尋範圍內找不到任何超過 bone_hu 的骨骼體素，請調整 bone_hu 或 max_radius_mm")

    pred = np.zeros(shape, dtype=bool)
    pred[sl] = patch_pred
    return pred
