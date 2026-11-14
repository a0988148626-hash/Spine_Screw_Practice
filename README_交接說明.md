# 交接說明：達文西脊椎手術相關影像演算法練習

> **此檔案是專案最早期（v1，尚未下載真實資料前）的規劃快照，已經過時。**
> 第 3、4、5 節描述的程式邏輯、已知限制、下一步，全部對應到 v1 的設計（HU 閾值＋連通元件、
> `erode_iter` 參數等），後續 v2～v4 已大幅改寫並用真實資料重新驗證過；「建議的下一步」列的
> 項目（下載資料、跑單案例、寫 batch_run.py、畫直方圖與 Bland–Altman 圖）也全部已完成。
> **目前實際狀態請以專案根目錄的 `README.md` 為準**，本檔僅保留作為最初規劃的歷史紀錄
> （背景與目標、資料來源調查過程仍有參考價值，第 3 節以後內容請勿直接採信）。

給接手的 Code 執行 session 使用。這份說明整理了前面討論的目標、已完成內容、程式碼位置、執行方式與下一步。

## 1. 背景與目標

使用者（Ryan Pan）想準備「醫療器材影像演算法」相關職缺，目標場景是**達文西機械手臂脊椎手術**。職缺工作項目包括：

1. 開發與維護醫療器材相關之影像處理演算法與視覺化系統
2. 設計與實作影像處理演算法（深度學習與傳統影像處理）
3. 開發醫療影像視覺化介面（手術導航、影像輔助）
4. 負責演算法驗證與確效，確保穩定性與準確性

## 2. 已討論並整理的資料來源

完整清單見 `resources/資料來源清單.md`。重點如下：

- 脊椎 CT 分割：VerSe 2019／2020（grand-challenge.org，需註冊，部分挑戰需同意條款）
- 腰椎 MRI 分割：SPIDER（Zenodo）
- 內視鏡／da Vinci 器械與深度：EndoVis 2017、Hamlyn Centre、SCARED、JIGSAWS
- 通用影像：MedMNIST v2、MSD、LIDC-IDRI（TCIA）、Kvasir-SEG、ISIC、DRIVE、BUSI
- 視覺化：3D Slicer SampleData、Visible Human Project、pydicom 測試檔

已確認：grand-challenge.org 有 Sign In／Register 連結，但各挑戰的資料下載權限需逐一到該挑戰頁面確認（來源：https://grand-challenge.org/ 與 https://grand-challenge.org/documentation/）。

## 3. 已完成的練習程式（`spine-screw-practice/`）

最小可行流程，串接以下步驟：

1. 讀取 VerSe CT 與標註（`src/io_utils.py`），統一成 RAS 座標
2. 以標註內部的種子點做骨骼分割（`src/segment.py`），HU 閾值 + 連通區域
3. 幾何模擬螺釘規劃（`src/plan.py`）：PCA 主軸為方向，中段高度後方表面點為進針點
4. 計算 Dice、HD95、進針點誤差（mm）、方向角度誤差（`src/metrics.py`）
5. 主程式 `run_pipeline.py` 輸出 JSON 與預測遮罩 NIfTI

### 執行範例

```bash
cd spine-screw-practice
pip install -r requirements.txt
python run_pipeline.py \
  --ct data/verse/<案例>_ct.nii.gz \
  --seg data/verse/<案例>_seg-vert_msk.nii.gz \
  --label 20
```

## 4. 已知限制（接手前必讀）

- **種子點來自 ground truth**：目前是半自動分割，評估的不是全自動流程。
- **分割方法簡陋**：HU 閾值會受骨質疏鬆、椎體接觸、金屬植入物影響，`bone_hu`、`erode_iter` 需依案例調整。
- **螺釘規劃是幾何近似**：未考慮椎弓根解剖、內外側角度與安全區，僅用於練習誤差計算流程。
- **VerSe 檔名與標籤編號尚未實機驗證**：`*_ct.nii.gz`、`*_seg-vert_msk.nii.gz` 與標籤 20 對應 L1，需以下載版本與官方說明為準。
- **未完成資料下載**：使用者尚未確認已註冊並下載 VerSe。
- 所有公開資料僅供練習，不應作為正式確效證據。

## 5. 建議的下一步（依優先順序）

1. 下載一個 VerSe 案例，用 3D Slicer 確認方向與標籤編號，必要時修正 `run_pipeline.py` 的參數。
2. 跑通單一案例，檢查輸出 JSON 與預測遮罩是否合理。
3. 撰寫 `batch_run.py`，批次跑多案例，輸出 CSV，計算平均值、標準差與分位數。
4. 把種子點改為全自動來源（例如固定比例位置），比較前後誤差。
5. 在規劃中加入椎弓根安全區限制，計算落入比例。
6. 繪製誤差直方圖與 Bland–Altman 圖，準備面試說明材料。

## 6. 給 Code 執行 session 的注意事項

- 所有指令請在虛擬環境中執行（Python 3.9 以上建議）。
- 大型 CT 檔案請先確認磁碟空間。
- 下載資料前，先確認使用者已同意各資料集的授權條款。
- 修改程式前，先確認執行結果可重現；每次實驗請記錄資料版本、參數與隨機種子。
- 本專案為練習用途，不得用於真實手術規劃。
