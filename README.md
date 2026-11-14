# spine-screw-practice

VerSe 脊椎 CT 的椎體分割與幾何螺釘規劃練習流程。僅供練習，不得用於臨床。

GitHub（private）：https://github.com/a0988148626-hash/Spine_Screw_Practice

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

## 相鄰椎體相對位移（脊椎滑脫 Meyerding 分級練習）

延伸現有的椎體分割與進針點估計，練習量測「上位椎體相對下位椎體在前後方向的滑移量」，
也就是脊椎滑脫（spondylolisthesis）判讀常用的 Meyerding 分級法的幾何版本。**這只是練習，
不是臨床工具**，量測邏輯與可信度評估如下。

### 設計邏輯

`src/adjacent_displacement.py` 的計算方式：

1. **椎體後緣位置**：直接重用 `src/plan.py` 的 `posterior_surface_point`（`plan_screw` 進針點
   用的同一套邏輯：中段高度附近、Y 最小＝最後方的表面點），取該椎體後緣在世界座標 Y 軸
   （人體前後軸）的位置，不另外重新實作一套判斷。
2. **AP 徑（前後徑）**：用下位椎體遮罩在 Y 軸方向的最大範圍（世界座標 max − min）粗略估計，
   不是臨床定義的「上終板前後徑」，只是幾何近似。
3. **位移量與滑脫百分比**：`displacement_mm = 上位椎體後緣Y − 下位椎體後緣Y`（世界座標 Y 軸
   正方向＝前方，所以正值＝上位椎體相對前滑／anterolisthesis，負值＝相對後滑／
   retrolisthesis）；`slip_percent = |displacement_mm| / AP徑 × 100`，依 Meyerding 規則分
   Grade I（0–25%）／II（25–50%）／III（50–75%）／IV（75–100%）／spondyloptosis（>100%）。
4. 這個函式本身不關心遮罩來源，GT 遮罩與預測遮罩（`segment_bone_component` 的輸出）都能直接
   餵進去算一次，才能比較兩者一致性（風格對應 `src/pipeline.py` 的 `run_case`）。

`batch_run_slip.py` 對 `--data-dir` 底下每個案例，把 VerSe 標籤編號相鄰（label 與 label+1
同時存在）的椎體視為相鄰配對（例如 label 20＆21、21＆22……），不需要額外的解剖知識庫，GT／
Pred 各算一次滑脫百分比，輸出逐配對 CSV 到 `outputs/batch_slip/slip_results.csv`：

```bash
python batch_run_slip.py --data-dir data/verse --out outputs/batch_slip
python plot_slip_report.py --csv outputs/batch_slip/slip_results.csv --out outputs/batch_slip/figures
```

`plot_slip_report.py` 直接 import `plot_report.py` 既有的中文字型設定、CSV 讀取與
Bland–Altman 繪圖函式（不重寫一份），輸出：

- `bland_altman_slip_percent.png`：GT／Pred 滑脫百分比一致性
- `grade_agreement.png`、`grade_agreement.json`：GT／Pred 的 Meyerding 分級差幾級（0／1／2 以上）

### 真實資料驗證結果

在同一組 VerSe'19 validation 真實資料上執行（34 個案例，跟主批次 `batch_run.py` 的
`n_cases` 一致——另外 3 個 `rawdata` 底下的 `split-*` 命名案例沒有對應標註，被跳過，
是既有 `find_cases` 的既定行為，不是這個模組新增的問題），共得到 **321 組相鄰椎體配對**：

| 指標 | 結果 |
|---|---|
| GT 分級分布 | Grade I：306 筆（95.3%）／Grade II：15 筆（4.7%）／III、IV、spondyloptosis：0 筆 |
| Pred 分級分布 | Grade I：308 筆／Grade II：13 筆 |
| 分級吻合度 | 一致 303/321（94.4%）／差 1 級 18/321（5.6%）／差 2 級以上 0/321 |
| 滑脫百分比 Pred − GT | bias +2.87 個百分點，std 7.78 |
| 滑脫百分比絕對誤差 | 平均 6.17、中位數 4.65、最大 38.06 個百分點 |
| 位移量（mm）Pred − GT | bias −1.13mm，std 6.48mm，絕對誤差平均 4.69mm、p95 14.0mm、最大 25.97mm |
| AP 徑（mm）GT／Pred 平均 | 75.0mm／58.5mm |

### 這個指標有多可信：誠實評估

**不要只看 94.4% 分級吻合度就以為這個量測可靠，以下是它站不住腳的地方：**

1. **完全依賴現有分割的準確度，而現有分割 dice 只有 ~0.55。** 這組真實資料上位移量的誤差
   上界（p95）約 14mm、最差到 26mm；換算成滑脫百分比，誤差最差到 38 個百分點——這已經
   超過 Meyerding 一整個分級的寬度（25 個百分點）。18 筆（5.6%）配對因此被分到錯一級的
   Grade，背後都是同一個原因：至少一側椎體的分割不夠準。
2. **AP 徑本身被系統性低估。** 橢球分割範圍比真實椎體小，GT 平均 AP 徑 75.0mm，Pred 平均只有
   58.5mm（低估約 22%）。因為 Meyerding 百分比的分母用的是這個被低估的 AP 徑，分子（位移量）
   誤差不需要很大，百分比就會被放大、系統性偏高——這正是 Pred 滑脫百分比 bias 為 +2.87
   個百分點（而不是 0）的主因，不是「位移量測得特別準」。
3. **位移量本身的 bias 比單一椎體進針點的 Y 方向 bias 小，是運氣好，不是方法本身更準。**
   單一椎體進針點的 Y 座標本身有約 +7.4mm 的系統性偏差（見上方「分割演算法與真實資料
   驗證」的 Bland–Altman 結果）。但這裡算的是**兩個相鄰椎體**的差值，只要兩側的系統性偏差
   方向、大小相近，相減後大部分會抵消，只留下隨機誤差——這組資料量到的位移量 bias
   （−1.13mm）確實比單側 Y bias（+7.4mm）小很多，但這是「系統性誤差剛好在相鄰椎體間
   高度相關」這個假設成立才有的結果，沒有驗證這個假設在所有案例、所有椎體區域都成立。
4. **這組真實資料裡沒有真正的脊椎滑脫案例。** GT 分級全部落在 Grade I／II，沒有 III、IV
   或 spondyloptosis，滑脫百分比最大值只有 44.26%——VerSe'19 validation 是一般 CT 資料集，
   不是脊椎滑脫病例的資料集。94.4% 的分級吻合度，衡量的是「在幾乎沒有真實滑脫的脊椎上，
   這個幾何量測有多穩定」，完全沒有驗證在真正中重度滑脫（Grade III 以上）的脊椎上，這個
   量測是否還站得住腳——分母（AP 徑）被低估的問題在真實滑脫越明顯時影響可能越大，也可能
   越小，這組資料無法回答。
5. **AP 徑、Meyerding 分級本身就是幾何近似，不是臨床定義。** 真正的 Meyerding 分級用的是
   「下位椎體上終板」的前後徑，這裡用整個椎體遮罩在 Y 軸的範圍粗略代替；後緣位置沿用
   `plan.py` 既有的「中段高度 slab、Y 最小」假設，也只是粗略對應，不是真正的終板平面。
6. **18 筆差一級的配對不是隨機分布，而是集中在頸椎區，跟分割參數只用腰椎／胸椎校準有關。**
   拆開這 18 筆的方向：10 筆落在 label 1–8（頸椎 C1-7／上胸椎），全部是「GT=II 被低估成
   Pred=I」；另外 8 筆落在 label 19–25（胸腰／腰椎交界），全部是「GT=I 被高估成 Pred=II」。
   `src/segment.py` 的 `bone_hu=20`、`max_radius_mm=22.0`、`posterior_stretch=1.7` 是只在
   腰椎、胸椎案例上網格搜尋校準出來的（見上方「分割演算法與真實資料驗證」），從沒針對體積
   明顯較小的頸椎另外調整或驗證過；頸椎椎體比腰椎小很多，固定 22mm 的搜尋半徑對頸椎可能
   相對過大，容易把分割範圍拉得比真實頸椎椎體更分散，進而讓這個方向的滑脫量測被稀釋、
   系統性低估。這點是分析這 18 筆差一級配對的分布時才發現的，目前分割參數與主批次驗證都
   還沒有另外針對頸椎做校準或分開統計 dice／hd95，是現有分割演算法本身未覆蓋到的已知缺口。

**結論**：94.4% 的分級吻合度在這組練習資料上是真的，但它反映的是「輕度、接近隨機誤差的滑脫
量測在幾乎沒有真實滑脫的真實 CT 上有多穩定」，不能延伸解讀成這個管線能用於真實脊椎滑脫判讀
——分割 dice 只有 0.55、AP 徑系統性低估 22%、完全沒有中重度滑脫案例驗證過，加上分割參數
從未針對頸椎另外校準（18 筆差一級配對裡，頸椎區 10 筆全部同方向低估），四個理由都足以讓這
個指標停在「練習」層級。

## 圖表說明報告（PDF）

```bash
python plot_report.py --csv outputs/real_batch_v4/batch_results.csv --out outputs/real_batch_v4/figures
python tools/make_report_pdf.py --fig-dir outputs/real_batch_v4/figures --out outputs/圖表說明報告.pdf
```

`tools/make_report_pdf.py` 把上方 v1～v4 版本演進總表，加上 `plot_report.py` 產生的 8 張圖表逐張說明（在量什麼、怎麼讀、這次結果的解讀），整理成一份 PDF，方便面試或交接時快速瀏覽，不用逐張圖自己讀程式碼。中文字型用 reportlab 內建 CID 字型，需要 `reportlab`（已在 `requirements.txt`）。報告內的版本演進敘事與數字是針對 v4 現況寫死的說明文字，不會隨 `--fig-dir` 指到的資料自動改變內容，之後若再出新版本需要同步更新腳本內文字。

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
- `bone_hu`／`max_radius_mm`／`posterior_stretch` 只在腰椎、胸椎案例上網格搜尋校準過，從沒針對體積明顯較小的頸椎另外調整或分開驗證；主批次的 dice／hd95 統計也沒有按脊椎區域（頸／胸／腰）分開報告，頸椎分割品質可能與統計平均值有落差（在「相鄰椎體相對位移」分析中已觀察到頸椎區的滑脫分級有系統性低估的跡象，見上方對應章節第 6 點）
- 螺釘規劃為幾何近似；方向估計已改成選「跟 Z 軸最平行的主軸」，真實資料上方向角度誤差平均約 19.5°（最大 60.2°），仍是粗略估計，不是臨床等級的精確規劃
- VerSe 檔名與標籤需以實際下載版本確認（已用 VerSe'19 validation 的 BIDS 版面驗證過）
- 相鄰椎體相對位移（脊椎滑脫 Meyerding 分級，見上方對應章節）完全建立在前述分割之上，
  誤差會直接疊加：真實資料上位移量誤差 p95 約 14mm、最差到 26mm，AP 徑（分母）被系統性
  低估約 22%；驗證樣本中沒有真正的中重度脊椎滑脫案例，僅供練習，不是臨床判讀工具
