# spine-screw-practice

VerSe 脊椎 CT 的椎體分割與幾何螺釘規劃練習流程。僅供練習，不得用於臨床。

GitHub（private）：https://github.com/a0988148626-hash/ryanpan1968

## 安裝

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## 執行

```bash
python run_pipeline.py \
  --ct data/verse/<案例>_ct.nii.gz \
  --seg data/verse/<案例>_seg-vert_msk.nii.gz \
  --label 20
```

輸出寫入 `outputs/`：結果 JSON 與預測遮罩 NIfTI。

## 分割演算法與真實資料驗證

`src/segment.py` 的骨骼分割邏輯曾在真實 VerSe'19 validation（37 個案例、355 筆案例＋標籤）上重新驗證並調整過一次：

**第一版**：HU 閾值取骨骼 → 侵蝕切開相鄰椎體接觸 → 取包含種子點的連通元件 → 膨脹填補。在合成資料上沒問題，但在真實資料上**失敗率 93%（330/355）**，而且全部敗在同一個原因：種子點（標註質心附近）落在真實椎體內部的鬆質骨／骨髓等低密度區，HU 值達不到門檻。嘗試把門檻降低到能讓種子點落入核心的程度（約 -300 HU）時，分割範圍會失控擴散到幾乎整個軀幹（dice 僅 0.013）——因為真實 CT 的鬆質骨 HU 與周圍軟組織高度重疊，不存在一個同時滿足「種子點落在門檻之上」與「不會蔓延出去」的全域 HU 門檻。

**第二版**：改成「以種子點為球心，半徑 `max_radius_mm`（預設 22mm，粗略對應單一椎體的空間範圍）內，用 HU 門檻 `bone_hu`（預設 20）篩出骨骼、填補孔洞」。分割範圍改由空間距離界定，不再需要「種子點必須落在門檻以上」這個易碎假設，因此理論上不會再因為密度不足而整批失敗。`bone_hu`、`max_radius_mm` 的預設值是在腰椎、胸椎各一組真實案例上網格搜尋校準出來的穩健設定，不是只對單一案例過擬合。

第二版跑完後，從 Bland–Altman 圖發現：預測的進針點 Y 座標（人體前後軸）有系統性偏差，bias 高達 +22.6mm 且 95% 一致性界限完全落在 0 以上（不是隨機誤差）。原因是正球體把椎體後側的椎弓／棘突（比前側的椎體本身延伸更遠）截斷了，導致 `plan.py` 找到的「最後方表面點」系統性地比標註更靠前。

**第三版**：把正球體改成「後側方向（`posterior_axis`，預設對應 Y 軸負方向）拉長 `posterior_stretch` 倍（預設 1.7）」的橢球，其餘方向仍是 `max_radius_mm`。拉長倍數同樣是在多個真實案例上網格搜尋校準，兼顧 dice 與 Y 方向偏差兩個目標。這版讓 dice、HD95、進針點誤差、Y 方向系統性偏差都明顯改善，但也讓 `plan.py` 的方向角度誤差不升反降、分布明顯雙峰化（355 筆中有 124 筆落在 160°～180°，幾乎完全相反方向）。

診斷發現：`plan.py` 原本的 `direction` 是取遮罩 PCA **最長軸**、再強制翻成指向 +Z（上方）。但真實椎體（尤其加上後側椎弓棘突後）的點雲，在左右（X）或前後（Y）方向的延伸常常比上下（Z，椎體高度）方向還長，最長軸因此經常不是脊柱走向。第二版正球體形狀接近各向同性，這個問題被「誤差接近隨機（~90°）」掩蓋掉；第三版把形狀刻意往 Y 軸拉長後，最長軸更明顯偏向 Y 軸，一旦這個軸的 Z 分量很小、接近與 Z 軸垂直，「強制翻成 +Z」對正負號就極度敏感，GT 與預測稍有差異就可能翻到相反的半邊。

**第四版（現狀）**：不再依賴特徵值大小來選主軸，改成在 PCA 的三個主軸裡，直接選「跟 Z 軸最平行」的那一軸（不管它的特徵值排第幾），再強制翻成指向 +Z。這樣选到的軸本來就有較大的 Z 分量，正負號翻轉不再是易碎的臨界判斷，而且能穩定對應到真正代表脊柱走向的那一軸。

重跑同一組 37 個真實案例（355 筆）的完整比較：

| | 第一版（侵蝕連通元件） | 第二版（正球體） | 第三版（後側拉長橢球） | 第四版（＋方向估計修正） |
|---|---|---|---|---|
| 成功率 | 25/355（7.0%） | 355/355（100%） | 355/355（100%） | 355/355（100%） |
| dice 平均／中位數 | 0.326／0.320（僅成功案例） | 0.509／0.512 | 0.548／0.563 | 0.548／0.563（同第三版，這版沒動分割） |
| hd95 平均 | 39.5 mm | 18.5 mm | 12.4 mm | 12.4 mm（同第三版） |
| 進針點誤差平均 | 35.3 mm | 27.3 mm | 17.1 mm | 17.1 mm（同第三版） |
| 進針點 Y 方向 bias（Bland–Altman） | — | +22.6mm（LoA 全落在 0 以上） | +7.4mm（LoA [−12.5, +27.3]） | +7.4mm（同第三版） |
| 方向角度誤差平均／中位數 | 97.8°／94.2° | 89.1°／89.1° | 107.1°／146.5°（雙峰化） | **19.5°／17.6°**（最大值僅 60.2°，無案例超過 90°） |

**結論**：第三版解決了進針點座標的系統性偏差，但連帶暴露出 `plan.py` 方向估計本身的脆弱設計；第四版把方向估計改成「選跟 Z 軸最平行的主軸」後一併解決，四個誤差指標（dice、HD95、進針點誤差、方向角度誤差）都同時達到目前最好的狀態，而且邏輯上更貼近真實解剖（脊柱走向本來就該對應「相對垂直」的那一軸，而不是點雲延伸最長的那一軸）。這個分割仍只是粗略的骨骼範圍估計（dice ~0.55），不是精確分割，螺釘規劃也仍為幾何近似——重點在於先用簡單方法把管線跑通、量化出真實資料的落差，而不是追求臨床等級的準確度。

## 批次執行（多案例統計）

```bash
python batch_run.py --data-dir data/verse --out outputs/batch
# 只跑特定標籤、不輸出每案例的預測遮罩（省空間）：
python batch_run.py --data-dir data/verse --labels 20,21,22 --out outputs/batch --no-masks
```

掃描 `--data-dir` 底下所有 `<case>_ct.nii.gz` / `<case>_seg-vert_msk.nii.gz` 配對，逐案例、逐標籤執行後輸出。支援兩種版面：合成資料的扁平目錄，或 VerSe 官方下載的 `rawdata/`／`derivatives/` BIDS 版面（會自動偵測）。

- `outputs/batch/batch_results.csv`：每個案例＋標籤一列（dice、hd95_mm、entry_error_mm、direction_error_deg）
- `outputs/batch/batch_summary.json`：各指標的 mean、std、median、p25、p75、min、max
- `outputs/batch/batch_errors.json`：失敗案例與錯誤訊息（若有案例執行失敗不會中斷整批）

沒有真實 VerSe 資料時，可用下列指令先產生幾個合成案例練習跑批次流程：

```bash
python tools/make_synthetic_case.py --out data/synthetic --n-cases 10 \
  --noise-std 60 --blur-sigma 1.2 --bone-hu-range 250,500 --seed 1
```

`--bone-hu-range` 讓每個案例的骨骼 HU 在範圍內隨機（模擬骨質密度差異），`--blur-sigma` 模擬 CT
邊界的部分體積效應，兩者配合雜訊才會讓 `segment.py` 的 HU 閾值分割在案例間出現真正有落差的
誤差（而不是每次都幾乎完美重現標註），直方圖與 Bland–Altman 圖也才看得出鑑別力。

## 繪製誤差直方圖與 Bland–Altman 圖

```bash
python plot_report.py --csv outputs/batch/batch_results.csv --out outputs/batch/figures
```

讀取 `batch_run.py` 輸出的 CSV，輸出到 `--out` 資料夾：

- `hist_dice.png`、`hist_hd95_mm.png`、`hist_entry_error_mm.png`、`hist_direction_error_deg.png`：各指標分布直方圖，標出 mean／median
- `bland_altman_volume_mm3.png`：GT／Pred 椎體體積一致性
- `bland_altman_entry_x_mm.png`、`..._y_mm.png`、`..._z_mm.png`：GT／Pred 進針點座標（x／y／z）一致性，標出 bias 與 ±1.96 SD 一致性界限

## 失敗案例分析

`batch_run.py` 遇到單一案例／標籤失敗時不會中斷整批，而是記錄到 `outputs/batch/batch_errors.json`。用以下指令分析失敗原因：

```bash
python tools/analyze_errors.py --errors outputs/batch/batch_errors.json --results outputs/batch/batch_results.csv
```

會把每筆失敗訊息比對到三種已知分類（對應下面「限制」列出的已知原因），統計各分類次數、計算整體失敗率，並針對每個分類給排查建議：

- **標籤編號錯誤**：VerSe 標籤編號與假設不同，需用 3D Slicer 確認實際標籤值
- **搜尋範圍內找不到骨骼**：骨質密度偏低或金屬植入物干擾，讓種子點周圍搜尋範圍內沒有超過 `bone_hu` 門檻的體素，需調整 `src/segment.py` 的 `bone_hu`／`max_radius_mm`
- **CT／標註形狀不一致**：檔案配對或重新取樣有問題
- 不屬於以上三種的歸類為「其他錯誤」，顯示原始訊息

完整分類結果（含逐案例明細）輸出到 `outputs/batch/batch_errors_analysis.json`。`--results` 可省略，省略時只看失敗案例分類，不計算失敗率。

## 限制

- 種子點來自標註（半自動），僅作為分割橢球中心的參考點
- HU 閾值＋後側拉長橢球的分割為簡化版（真實資料 dice 約 0.55，見上方「分割演算法與真實資料驗證」）
- 螺釘規劃為幾何近似；方向估計已改成選「跟 Z 軸最平行的主軸」，真實資料上方向角度誤差平均約 19.5°（最大 60.2°），仍是粗略估計，不是臨床等級的精確規劃
- VerSe 檔名與標籤需以實際下載版本確認（已用 VerSe'19 validation 的 BIDS 版面驗證過）
