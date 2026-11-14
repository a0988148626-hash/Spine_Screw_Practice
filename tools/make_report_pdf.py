# -*- coding: utf-8 -*-
"""
把 plot_report.py 產生的 8 張圖表整理成一份附說明文字的 PDF 報告（含 v1～v4 版本演進總表），
方便面試或交接時快速瀏覽，不用逐張圖自己讀程式碼。

用法：
    python tools/make_report_pdf.py
    python tools/make_report_pdf.py --fig-dir outputs/real_batch_v4/figures --out outputs/圖表說明報告.pdf

需要 reportlab（見 requirements.txt）；中文字型用 reportlab 內建的 CID 字型 MSung-Light，
預設的 UniGB-UCS2-H 編碼是簡體（Adobe-GB1）用的，這裡改成 UniCNS-UCS2-H（Adobe-CNS1，繁體）
才能正確渲染，否則 poppler／部分 PDF 檢視器會抱怨找不到 CMap。
"""

import argparse
from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak,
)
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase import cidfonts
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

cidfonts.defaultUnicodeEncodings["MSung-Light"] = ("cht", "UniCNS-UCS2-H")
pdfmetrics.registerFont(UnicodeCIDFont("MSung-Light"))
pdfmetrics.registerFontFamily(
    "MSung-Light", normal="MSung-Light", bold="MSung-Light", italic="MSung-Light", boldItalic="MSung-Light"
)

FONT = "MSung-Light"
FONT_BOLD = "MSung-Light"

styles = {
    "title": ParagraphStyle("title", fontName=FONT_BOLD, fontSize=20, leading=26, alignment=TA_CENTER, spaceAfter=6),
    "subtitle": ParagraphStyle("subtitle", fontName=FONT, fontSize=11, leading=16, alignment=TA_CENTER, textColor=colors.HexColor("#555555"), spaceAfter=20),
    "h1": ParagraphStyle("h1", fontName=FONT_BOLD, fontSize=15, leading=20, spaceBefore=14, spaceAfter=8, textColor=colors.HexColor("#1a3a5c")),
    "h2": ParagraphStyle("h2", fontName=FONT_BOLD, fontSize=12.5, leading=17, spaceBefore=10, spaceAfter=6, textColor=colors.HexColor("#2a5a8a")),
    "body": ParagraphStyle("body", fontName=FONT, fontSize=10, leading=15.5, spaceAfter=8, alignment=TA_LEFT),
    "caption": ParagraphStyle("caption", fontName=FONT, fontSize=9, leading=13, alignment=TA_CENTER, textColor=colors.HexColor("#666666"), spaceAfter=14),
    "note": ParagraphStyle("note", fontName=FONT, fontSize=9.5, leading=14, leftIndent=10, textColor=colors.HexColor("#444444"), spaceAfter=8),
}


def build_report(fig_dir: Path, out_pdf: Path):
    def img(name, width=150 * mm):
        path = fig_dir / name
        im = Image(str(path))
        ratio = im.imageHeight / im.imageWidth
        im.drawWidth = width
        im.drawHeight = width * ratio
        return im

    out_pdf.parent.mkdir(parents=True, exist_ok=True)
    doc = SimpleDocTemplate(
        str(out_pdf), pagesize=A4,
        topMargin=20 * mm, bottomMargin=18 * mm, leftMargin=20 * mm, rightMargin=20 * mm,
    )

    story = []

    # ---------- 封面 / 概述 ----------
    story.append(Spacer(1, 8 * mm))
    story.append(Paragraph("VerSe 真實脊椎 CT 驗證報告", styles["title"]))
    story.append(Paragraph(f"{fig_dir.as_posix()} 圖表說明（第四版結果）", styles["subtitle"]))

    story.append(Paragraph("資料與方法", styles["h1"]))
    story.append(Paragraph(
        "本報告說明對 VerSe'19 validation 真實脊椎 CT 資料集（37 個案例、共 355 筆「案例＋椎體標籤」組合）"
        "執行分割與螺釘規劃練習流程後，batch_run.py／plot_report.py 產生的 8 張圖表的意義與判讀方式。"
        "流程：讀取 CT 與標註 → 以標註質心附近取種子點 → 以種子點為中心、往後側拉長的橢球範圍內用 HU 門檻"
        "篩出骨骼（src/segment.py）→ 用 PCA 計算椎體主軸（挑與 Z 軸最平行的那一軸）與進針點（src/plan.py）"
        "→ 與標註（GT）比對計算各項誤差指標。", styles["body"],
    ))

    story.append(Paragraph("四版演算法的演進", styles["h1"]))
    evo_data = [
        ["版本", "分割方式", "方向估計", "主要問題／改善"],
        ["v1", "HU 閾值＋侵蝕連通元件", "PCA 最長軸", "真實資料失敗率 93%"],
        ["v2", "種子點為球心的正球體", "PCA 最長軸", "成功率 100%，但進針點 Y 方向系統性偏差 +22.6mm"],
        ["v3", "後側拉長 1.7 倍的橢球", "PCA 最長軸", "Y 偏差降到 +7.4mm，但方向角度誤差惡化、雙峰化"],
        ["v4", "（同 v3）", "選跟 Z 軸最平行的主軸", "方向角度誤差從 107°／146° 降到 19.5°／17.6°"],
    ]
    evo_tbl = Table(evo_data, colWidths=[12 * mm, 46 * mm, 38 * mm, 60 * mm])
    evo_tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.3),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3a5c")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f2f6fa")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(evo_tbl)
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("v1至v4 量化結果總表（同一組 37 案例、355 筆）", styles["h1"]))
    summary_data = [
        ["指標", "v1", "v2", "v3", "v4（本報告）"],
        ["成功率", "7.0%", "100%", "100%", "100%"],
        ["dice 平均／中位數", "0.326*／0.320*", "0.509／0.512", "0.548／0.563", "0.548／0.563"],
        ["HD95 平均", "39.5mm", "18.5mm", "12.4mm", "12.4mm"],
        ["進針點誤差平均", "35.3mm", "27.3mm", "17.1mm", "17.1mm"],
        ["進針點 Y bias", "—", "+22.6mm", "+7.4mm", "+7.4mm"],
        ["方向角度誤差平均／中位數", "97.8°／94.2°", "89.1°／89.1°", "107.1°／146.5°", "19.5°／17.6°"],
    ]
    sum_tbl = Table(summary_data, colWidths=[38 * mm, 26 * mm, 26 * mm, 26 * mm, 32 * mm])
    sum_tbl.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.3),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a3a5c")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cccccc")),
        ("BACKGROUND", (-1, 1), (-1, -1), colors.HexColor("#dceaf7")),
        ("ROWBACKGROUNDS", (0, 1), (-2, -1), [colors.white, colors.HexColor("#f2f6fa")]),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(sum_tbl)
    story.append(Paragraph("* v1 的 dice／HD95 只統計 25 個「成功」案例，其餘 330 筆（93%）直接失敗、未計入。", styles["caption"]))
    story.append(Paragraph(
        "下面每張圖都附上：這個指標在量什麼、圖上的線代表什麼、以及這次（v4）真實資料跑出來的數字該怎麼"
        "解讀。所有分割結果都只是粗略的骨骼範圍估計（dice ~0.55），不是精確分割，數字沒有臨床意義，"
        "僅供練習流程驗證。", styles["body"],
    ))

    story.append(PageBreak())

    # ---------- 1. Dice ----------
    story.append(Paragraph("1. Dice 係數分布 — hist_dice.png", styles["h2"]))
    story.append(img("hist_dice.png"))
    story.append(Paragraph("圖中紅色虛線＝平均值，綠色虛線＝中位數", styles["caption"]))
    story.append(Paragraph(
        "<b>這張圖在量什麼：</b>Dice 係數衡量預測遮罩與標註（GT）遮罩的重疊程度，定義為 "
        "2×(交集體素數) / (預測體素數 + GT 體素數)。範圍 0至1，1 代表完全重疊，0 代表完全不重疊，"
        "是分割準確度最常用的單一指標。", styles["body"],
    ))
    story.append(Paragraph(
        "<b>怎麼讀：</b>橫軸是 355 筆案例各自的 dice 值，縱軸是落在該區間的案例數（直方圖）。"
        "分布越集中在右側（接近 1）、越窄，代表分割越穩定準確。", styles["body"],
    ))
    story.append(Paragraph(
        "<b>這次結果：</b>平均 0.548、中位數 0.563，分布集中在 0.5至0.62 之間（p25=0.50、p75=0.62），"
        "沒有出現 0（完全失敗）的案例，也沒有失敗案例——相較 v1（93% 直接失敗）是質的改變，相較 v2"
        "（平均 0.509）也因為後側橢球更貼近真實椎體輪廓而再進步一些。這一步分割從 v3 開始就沒再變動。", styles["body"],
    ))

    story.append(Spacer(1, 4 * mm))

    # ---------- 2. HD95 ----------
    story.append(Paragraph("2. HD95 分布 — hist_hd95_mm.png", styles["h2"]))
    story.append(img("hist_hd95_mm.png"))
    story.append(Paragraph("單位：mm；紅色虛線＝平均值，綠色虛線＝中位數", styles["caption"]))
    story.append(Paragraph(
        "<b>這張圖在量什麼：</b>HD95（95th percentile Hausdorff Distance）是預測邊界與 GT 邊界之間，"
        "取第 95 百分位的最大距離誤差（單位 mm）。比直接取最大距離更不受極少數離群雜訊點影響，更能反映"
        "「絕大部分邊界」的誤差大小。數值越小越好。", styles["body"],
    ))
    story.append(Paragraph(
        "<b>這次結果：</b>平均 12.4mm、中位數 11.7mm。相較 v1（平均 39.5mm，少數案例分割蔓延到整個軀幹"
        "把平均拉得很高）大幅下降，相較 v2（平均 18.5mm，單純球體）也再下降了三分之一——因為橢球的"
        "形狀更貼近真實椎體的輪廓，邊界自然更準。12mm 以真實椎體（約 30至60mm）的尺寸來說仍偏大，"
        "反映這仍是粗略的幾何近似，不是精確分割。", styles["body"],
    ))

    story.append(PageBreak())

    # ---------- 3. entry error ----------
    story.append(Paragraph("3. 進針點誤差分布 — hist_entry_error_mm.png", styles["h2"]))
    story.append(img("hist_entry_error_mm.png"))
    story.append(Paragraph("單位：mm；紅色虛線＝平均值，綠色虛線＝中位數", styles["caption"]))
    story.append(Paragraph(
        "<b>這張圖在量什麼：</b>螺釘規劃（src/plan.py）會在預測遮罩與 GT 遮罩上各自算出一個「進針點」"
        "（椎體中段、偏後側的表面點），這張圖是兩者之間的歐式距離（3D 直線距離，mm）。", styles["body"],
    ))
    story.append(Paragraph(
        "<b>這次結果：</b>平均 17.1mm、中位數 16.6mm，相較 v2（平均 27.3mm）大幅下降——主要是 v3 把"
        "分割範圍往後側拉長，不再把椎弓棘突截斷，讓「最後方表面點」這個進針點定義能抓到更接近真實的"
        "位置（詳見下面 Bland–Altman 進針點 Y 座標圖）。v4 只改了方向估計，沒有再動分割或進針點定義，"
        "所以這個指標跟 v3 相同。", styles["body"],
    ))

    story.append(Spacer(1, 4 * mm))

    # ---------- 4. direction error ----------
    story.append(Paragraph("4. 方向角度誤差分布 — hist_direction_error_deg.png", styles["h2"]))
    story.append(img("hist_direction_error_deg.png"))
    story.append(Paragraph("單位：度；紅色虛線＝平均值，綠色虛線＝中位數", styles["caption"]))
    story.append(Paragraph(
        "<b>這張圖在量什麼：</b>用 PCA 分別在預測遮罩與 GT 遮罩上算出的「椎體主軸方向」（代表建議的"
        "螺釘置入方向）之間的夾角，單位是度。0 度代表方向完全一致，角度越大代表偏差越大；90 度代表"
        "兩個方向幾乎無關，接近 180 度代表幾乎完全相反。", styles["body"],
    ))
    story.append(Paragraph(
        "<b>v2／v3 曾經出現的問題：</b>這個指標走過一段彎路，誠實記錄如下。v2 的分割範圍是正球體"
        "（接近各向同性），PCA 最長軸在這種形狀上本來就不穩定，誤差接近隨機（平均 89.1°）。v3 把分割"
        "範圍往後側拉長以修正進針點 Y 座標偏差後，形狀不再對稱，但最長軸因此明顯偏向前後（Y）軸，"
        "不是脊柱真正的上下走向；plan.py 原本的規則是「取 PCA 最長軸、強制翻成指向 +Z」，當這個軸的 "
        "Z 分量很小時，翻轉正負號非常敏感，GT 與預測稍有差異就可能翻到相反方向——v3 的誤差因此不升反降，"
        "平均飆到 107.1°，中位數 146.5°，355 筆裡有 124 筆落在 160°至180°（幾乎完全相反）。", styles["body"],
    ))
    story.append(Paragraph(
        "<b>v4 的修正與這次結果：</b>不再依賴特徵值大小選主軸，改成在三個主軸裡直接挑「跟 Z 軸最平行」"
        "的那一軸，再翻成指向 +Z。這個軸本來就有較大的 Z 分量，翻轉正負號不再是易碎的臨界判斷。這次"
        "結果：平均 19.5°、中位數 17.6°、最大值僅 60.2°（355 筆裡沒有任何一筆超過 90°）——不只比"
        "惡化的 v3 好非常多，也比原本「看似正常」的 v2（89.1°）好了將近 4.5 倍，因為 v2 的 89° 其實是"
        "「誤差接近隨機」的假象，並不是真的準。", styles["body"],
    ))

    story.append(PageBreak())

    # ---------- 5. BA volume ----------
    story.append(Paragraph("5. Bland–Altman：椎體體積一致性 — bland_altman_volume_mm3.png", styles["h2"]))
    story.append(img("bland_altman_volume_mm3.png"))
    story.append(Paragraph("橫軸＝(GT+Pred)/2，縱軸＝Pred−GT；紅線＝bias，綠虛線＝±1.96 SD 一致性界限", styles["caption"]))
    story.append(Paragraph(
        "<b>這張圖在量什麼：</b>Bland–Altman 圖是比較兩種測量方法是否一致的標準統計圖。橫軸是 GT 與"
        "預測值的平均（量測的大小），縱軸是兩者的差值（Pred − GT）。紅線是所有差值的平均（bias，"
        "系統性偏差），兩條綠色虛線是 bias ± 1.96 個標準差，涵蓋約 95% 的差值範圍（一致性界限"
        "limits of agreement, LoA）——範圍越窄，代表兩者一致性越好。", styles["body"],
    ))
    story.append(Paragraph(
        "<b>這次結果：</b>bias ≈ +7528 mm³（GT 平均體積 39,239 mm³、預測平均 46,767 mm³，預測整體"
        "略大於真實值），95% 一致性界限約 [−24,850, +39,907] mm³，範圍仍寬。這是 v3 把分割範圍往後側"
        "拉長帶來的副作用：體積從原本 v2 的系統性低估（bias −3561），變成系統性高估——因為拉長橢球"
        "同時多包進了一些原本不屬於這個椎體的後側軟組織／鄰近結構。體積一致性是目前還沒特別優化的"
        "指標，下一步如果要改善，會是分割形狀的進一步修正方向。", styles["body"],
    ))

    story.append(Spacer(1, 4 * mm))

    # ---------- 6/7/8. BA entry x/y/z ----------
    story.append(Paragraph("6–8. Bland–Altman：進針點座標一致性（X／Y／Z）", styles["h2"]))
    story.append(img("bland_altman_entry_x_mm.png", width=85 * mm))
    story.append(Spacer(1, 2 * mm))
    story.append(img("bland_altman_entry_y_mm.png", width=85 * mm))
    story.append(Spacer(1, 2 * mm))
    story.append(img("bland_altman_entry_z_mm.png", width=85 * mm))
    story.append(Paragraph("由上至下：X／Y／Z 座標；紅線＝bias，綠虛線＝±1.96 SD 一致性界限", styles["caption"]))
    story.append(Paragraph(
        "<b>這張圖在量什麼：</b>把進針點誤差拆成 X／Y／Z 三個方向分別看，才能知道誤差是「三個方向平均"
        "分散」還是「集中在某一個方向上」——這對判斷誤差的物理成因很關鍵。", styles["body"],
    ))
    story.append(Paragraph(
        "<b>這次結果：</b>X 方向 bias 僅 2.4mm（LoA [−23.4, +28.2]mm）、Z 方向 bias 僅 0.9mm"
        "（LoA [−8.1, +9.8]mm），兩者都接近 0、對稱分布，屬於隨機誤差。<b>Y 方向 bias 已經從 v2 的"
        "+22.6mm（完全落在 0 以上）大幅縮小到 +7.4mm</b>（LoA [−12.5, +27.3]，不再完全偏向一側），"
        "這正是這一輪修正最初要解決的問題：v2 的正球體把椎體後側的椎弓／棘突截斷，讓「最後方表面點」"
        "系統性地比 GT 更靠前；v3 把後側方向拉長 1.7 倍後，這個系統性偏差大幅縮小，剩下的 +7.4mm"
        "可以理解為橢球形狀仍無法完全貼合每個案例實際的後側延伸長度（有些案例拉得不夠、有些拉過頭）。", styles["body"],
    ))

    story.append(PageBreak())
    story.append(Paragraph("小結", styles["h1"]))
    story.append(Paragraph(
        "從 v1 到 v4，每一版都是「用真實資料跑出問題 → 診斷根因 → 修正 → 量化驗證改善」：v1→v2 解決"
        "了「完全失敗」的問題，v2→v3 解決了進針點 Y 方向的系統性偏差，v3→v4 解決了 v3 連帶暴露出來的"
        "方向估計脆弱性。目前 dice（0.548）、HD95（12.4mm）、進針點誤差（17.1mm）、方向角度誤差"
        "（19.5°）四項指標都達到目前最好的狀態，Y 方向系統性偏差也已大幅縮小。尚未處理、下一步值得"
        "優先考慮的是：體積一致性偏差（v3 之後轉為系統性高估）、以及進針點 Y 方向殘餘的 +7.4mm 偏差。", styles["body"],
    ))
    story.append(Paragraph(
        f"本報告對應資料：{fig_dir.as_posix()}（batch_results.csv／batch_summary.json／figures/）。", styles["note"],
    ))

    doc.build(story)
    return out_pdf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fig-dir", default="outputs/real_batch_v4/figures", help="plot_report.py 輸出的圖表資料夾")
    parser.add_argument("--out", default="outputs/圖表說明報告.pdf", help="輸出 PDF 路徑")
    args = parser.parse_args()

    out_pdf = build_report(Path(args.fig_dir), Path(args.out))
    print("DONE:", out_pdf)


if __name__ == "__main__":
    main()
