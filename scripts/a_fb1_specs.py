"""FB1 (local-gpu-v1) 复核用的关注行、说明、金额候选与补漏提示。"""

from __future__ import annotations

SCORE_THRESHOLD = 0.90
STRICT_SAMPLES = {"cord_train_0205", "cord_train_0214"}  # 模糊/遮挡较多，统一继续用 0.90，仅备注
STRICT_THRESHOLD = 0.90

# 按 OCR 文本子串（不区分大小写）强制进入文字确认页的行：反馈点名行、打码区噪声、已知 OCR 误读。
MANUAL_WATCH: dict[str, list[tuple[str, str]]] = {
    "cord_train_0017": [("HOME", "masked_area_noise"), ("24,500", "feedback_amount_line")],
    "cord_train_0037": [("13,500", "feedback_amount_line")],
    "cord_train_0059": [("25,000", "feedback_amount_line")],
    "cord_train_0182": [("1ROASTED", "quantity_merged_check"), ("SUBAR", "known_ocr_error"),
                        ("22,500", "feedback_amount_line")],
    "cord_train_0205": [("XXI", "logo_or_mask_check"), ("cafe", "logo_or_mask_check"),
                        ("45.000", "feedback_amount_line")],
    "cord_train_0214": [("Dendens", "known_ocr_error"), ("TAX 102", "known_ocr_error"),
                        ("2.00 ITEMS", "check_symbols"), ("58.000", "feedback_amount_line"),
                        ("26.000", "check_thousands_sep"), ("27.000", "check_thousands_sep"),
                        ("5.300", "check_thousands_sep"), ("-300", "check_thousands_sep"),
                        ("42.000", "check_thousands_sep")],
    "cord_train_0058": [("Change:", "feedback_target"), ("15,000,00", "known_ocr_punct_error")],
    "cord_train_0069": [("CHOCO DONUT PRETZEL", "feedback_target")],
    "cord_train_0074": [("APPLE CREAMCHEESE PASTRY", "feedback_target")],
    "cord_train_0114": [("Silky Cotton Candy", "feedback_target"), ("DEBIT EDC", "check_leading_symbol")],
    "cord_train_0120": [("SAM DA SOO", "feedback_target")],
    "cord_train_0157": [("100%", "check_punct_spacing"), ("S-Matcha", "feedback_target"),
                        ("Ovaltine", "check_truncated_word")],
}

SAMPLE_NOTES: dict[str, str] = {
    "cord_train_0017": "顶部与底部为人工打码区（不标、不恢复）。OCR 在打码区产生 HOME/WIACE/MNCG/IA/E 等噪声行，请在文字确认页逐条删除；正文从 1 RB. COKLAT BAR 开始，金额 DUE 24,500。",
    "cord_train_0037": "顶部为人工打码区（不标；OCR 噪声行 Re 请删除）。请核对 TL 行金额前符号（OCR 为 -13,500，原图似有短横/点状印迹），以及 TOTAL/SUBTOTAL 等 13,500 相关行。",
    "cord_train_0059": "顶部店名 logo（MARUGAME UDON 图形）与打码区不标，OCR 噪声行请删除；正文从 1 ROASTED MT 开始。请核对 GRAND TOTAL 与 ~CASH[25,000] 行首符号。底部仅虚线分隔线，无文字。",
    "cord_train_0182": "正文清晰；OCR 把数量 1 与品名合并为 1ROASTED MT (R )，请核对；SUBAR HALF 应为 SUGAR HALF。SUGAR 前灰色小块为脱敏/图形不标。底部撕口处有残缺行，见补漏候选。",
    "cord_train_0205": "顶部 XXI cafe 标志框（打码/店标，按既有口径不标，OCR 行已在文字确认页由你决定删留）；其下店址打码条与底部打码条不标。正文从 Lemon Tea 起；反馈总额 45,000。",
    "cord_train_0214": "顶部与底部为人工打码区（不标；噪声行请删除）。Dendens→Dendeng PDS、TAX 102→TAX 10%、CASH 右侧 190.400 为 OCR 误读（原图 100.000）；另请核对 2.00 ITEMS 与金额行 58.000。",
    "cord_train_0058": "顶部/底部大块打码不标；价格旁小灰块为脱敏/图形不标（价格行本身可读）。反馈点名 Change: 行；OCR 把 Change 数值读成 15,000,00（原图 15.000,00），请按原图定稿。",
    "cord_train_0069": "顶部与底部打码块不标；正文 10 行清晰。反馈点名 1 CHOCO DONUT PRETZEL（既有 OCR 已读到，请逐字核对）。",
    "cord_train_0074": "顶部与底部打码块不标；正文 8 行清晰。反馈点名 2 APPLE CREAMCHEESE PASTRY（请逐字核对）。",
    "cord_train_0114": "顶部 PUYO 标志/店址与底部大面积为打码区，不标；OCR 漏检 CHANGE 右侧可读的 0，底部残缺行 Barang yang 见补漏候选。反馈点名 Silky Cotton Candy；[D] DEBIT EDC BCA 行首有小横线印迹请核对。",
    "cord_train_0120": "顶部打码区不标，OCR 首行 TINELAETJAINE 为打码区噪声请删除；正文清晰。反馈点名 1 SAM DA SOO MINERAL WATER。",
    "cord_train_0157": "顶部 Ki- 标志/打码区与底部打码区不标；正文从 2X S-Matcha 起。请核对 100%,Less Ice 的空格/逗号、2X S-Ovaltine Macchiat @22,000 的拼写；反馈点名 2X S-Matcha Macchiato @25,000。",
}

REUSED_NOTES: dict[str, str] = {
    "cord_train_0012": "复用 RD1 最终标注（21 框，total_amount=96000）；反馈 total_amount=96000 与既有标注一致（Rounding 行与 Total 行各有一个 96,000 框）。请在叠加图核对框位，并在金额页确认 96000。",
    "cord_train_0070": "复用 RD1 最终标注（16 框，total_amount=178200）；反馈 wrong_text=1 PIRATES TREASURE 与既有 L4 完全一致。请在叠加图核对 L4 位置，并在金额页确认 178200。",
    "cord_train_0080": "复用 RD1 最终标注（12 框，total_amount=17999）；反馈 wrong_text=Jumlah Item 指向既有 L6，但既有文字为 Jumlan Item（与反馈候选不同）。已在文字确认页列出 L6，请对照原图定稿。",
    "cord_train_0244": "复用 RD1 最终标注（13 框，total_amount=48000）；反馈 wrong_text=BASO TAHU BIHUN 指向既有 L3，但既有文字为 BASO TAHU BIHLN（与反馈候选不同）。已在文字确认页列出 L3，请对照原图定稿。",
    "cord_train_0030": "复用 RD2 最终标注（17 框，total_amount=9000）；反馈 total_amount=9000 与既有 TOTAL 9,000 一致。请在叠加图核对框位，并在金额页确认 9000。",
    "cord_train_0183": "复用 RD2 最终标注（12 框，total_amount=15000）；反馈 total_amount=15000 与既有 15,000 一致。请在叠加图核对框位，并在金额页确认 15000。",
    "cord_train_0195": "复用 RD2 最终标注（12 框，total_amount=31500）；反馈 wrong_text=1 CRISPY APPLE RAISIN PASTR 与既有 L1 完全一致。请在叠加图核对 L1 位置，并在金额页确认 31500。",
    "cord_train_0015": "复用 RD2 最终标注（18 框，total_amount=304326）；反馈 wrong_text=SVC CHG 6% 与既有 L13 完全一致。请在叠加图核对 L13 位置，并在金额页确认 304326。",
}

# 复用标注中需要 A 对照原图定稿的反馈位置行：sample -> [(line_no, feedback_candidate)]
REUSED_TEXT_ROWS: dict[str, list[tuple[int, str]]] = {
    "cord_train_0080": [(6, "Jumlah Item")],
    "cord_train_0244": [(3, "BASO TAHU BIHUN")],
}

# 金额候选：(candidate, alt_candidate, evidence_label, confidence, note, crop_box)
AMOUNT_CANDIDATES: dict[str, tuple[str, str, str, str, str, tuple[int, int, int, int] | None]] = {
    "cord_train_0012": ("96000", "", "Total", "高", "既有 RD1 标注 total_amount=96000（Rounding 96,000 / Total 96,000）；反馈候选 96000 一致；仍请对照裁图确认。", None),
    "cord_train_0017": ("24500", "", "DUE/SUBTOTAL", "高", "RB. COKLAT BAR 8,000 + RB. CREPES TUNA 9,000 + RB. SISIR PANDAN 7,500 = 24,500；SUBTOTAL/DUE 均 24,500；CASH 50,000 / CHANGE 25,500；反馈候选 24500 一致。", (0, 490, 576, 720)),
    "cord_train_0030": ("9000", "", "TOTAL", "高", "既有 RD2 标注 total_amount=9000（TOTAL 9,000）；反馈候选 9000 一致。", None),
    "cord_train_0037": ("13500", "", "TL/SUBTOTAL", "高", "SUBTOTAL 12,273 + TAX 10% 1,227 = TL 13,500；CASH 14,000 / CG 500；反馈候选 13500 一致。", (0, 460, 864, 940)),
    "cord_train_0059": ("25000", "", "GRAND TOTAL", "高", "SUB. TOTAL 25,000；GRAND TOTAL 25,000；~CASH[25,000] 25,000；另有 Disc -2,500 / T-CASH 18,000 为付款拆分；反馈候选 25000 一致。", (0, 960, 864, 1210)),
    "cord_train_0182": ("22500", "", "TOTAL SALES", "高", "SUB TOTAL 25,000 − Disc product 2,500 = TOTAL SALES 22,500；T-CASH 18,000；反馈候选 22500 一致。", (0, 420, 576, 740)),
    "cord_train_0183": ("15000", "", "Total", "高", "既有 RD2 标注 total_amount=15000（15,000）；反馈候选 15000 一致。", None),
    "cord_train_0205": ("45000", "", "TOTAL", "高", "Lemon Tea (L) 25.000 + Popcorn Salt (S) 20.000 = TOTAL 45.000；CASH 50.000 / CHANGE 5.000；中间税/折扣显示模糊但合计与付款互证；反馈候选 45000 一致。", (0, 780, 864, 1140)),
    "cord_train_0214": ("58000", "", "TOTAL", "高", "Rames Ayam 26.000 + Dendeng PDS 27.000 + TAX 10% 5.300 − DISC 300 = TOTAL 58.000；CASH 100.000 / CHANGE 42.000；反馈候选 58000 一致。", (0, 990, 1108, 1290)),
    "cord_train_0058": ("35000", "", "Total.", "高", "画面 Total. 35.000,00（即 35000.00，按数值记 35000）；Tendered 50.000,00 − Change 15.000,00 = 35.000,00；本图反馈为文字错误 Change:，金额独立确认。", (0, 1000, 864, 1296)),
    "cord_train_0069": ("23000", "", "TOTAL", "高", "TOTAL 23,000；CASH 23,000；CHANGE 0；本图反馈为文字错误，金额独立确认。", (0, 560, 720, 800)),
    "cord_train_0070": ("178200", "", "Total", "高", "既有 RD1 标注 total_amount=178200；本图反馈为文字错误，金额独立确认。", None),
    "cord_train_0074": ("26000", "", "TOTAL", "高", "TOTAL 26,000；CASH 100,000 / CHANGE 74,000；本图反馈为文字错误，金额独立确认。", (0, 360, 576, 540)),
    "cord_train_0080": ("17999", "", "Grand Total", "高", "既有 RD1 标注 total_amount=17999；本图反馈为文字错误 Jumlah Item，金额独立确认。", None),
    "cord_train_0114": ("70000", "", "GRAND TOTAL", "高", "Sub Total 70,000；GRAND TOTAL 70,000；DEBIT EDC BCA 70,000；CHANGE 0；本图反馈为文字错误，金额独立确认。", (0, 840, 864, 1210)),
    "cord_train_0120": ("34000", "", "TOTAL", "高", "1 SAM DA SOO MINERAL WATER 16,000 + 2 TWIST DONUT 18,000 = TOTAL 34,000；CASH 50,000 / CHANGE 16,000；本图反馈为文字错误，金额独立确认。", (0, 610, 864, 900)),
    "cord_train_0157": ("94000", "", "Total", "高", "2X S-Matcha Macchiato 50,000 + 2X S-Ovaltine Macchiat 44,000 = Total 94,000；Cash 100,000 / CHANGE 6,000；本图反馈为文字错误，金额独立确认。", (0, 930, 864, 1210)),
    "cord_train_0195": ("31500", "", "Total", "高", "既有 RD1 标注 total_amount=31500；本图反馈为文字错误，金额独立确认。", None),
    "cord_train_0244": ("48000", "", "Total", "高", "既有 RD1 标注 total_amount=48000；本图反馈为文字错误 BASO TAHU BIHUN，金额独立确认。", None),
    "cord_train_0015": ("304326", "", "Total", "高", "既有 RD2 标注 total_amount=304326；本图反馈为文字错误 SVC CHG 6%，金额独立确认。", None),
}

# 补漏候选（A 在整图检查页确认后再写入）：sample -> list of dicts
MISSING_HINTS: dict[str, list[dict]] = {
    "cord_train_0114": [
        {"key": "change_zero", "bbox_px": [808, 1128, 828, 1162],
         "title": "CHANGE 行右侧数值 0 漏检", "kind": "add_readable", "suggested_text": "0",
         "crop_box": [600, 1080, 864, 1220],
         "description": "放大裁图可见 CHANGE 同行右侧清晰印有 0，与左侧 GRAND TOTAL/DEBIT 金额列右对齐；建议补可读框 '0'。请选择同意补框或指定其他处理。"},
        {"key": "bottom_barang", "bbox_px": [228, 1278, 470, 1296],
         "title": "底部残缺并被右侧打码截断的文本行", "kind": "partial_line", "suggested_text": "Barang yang",
         "crop_box": [140, 1240, 864, 1296],
         "description": "底部边缘可见 'Barang yang'（下半截被图片底边裁切，右侧余下文字为人工打码块）。按 text_line-v1 部分遮盖行可按可见内容处理，也可判自然不可读保框 legible=false 或视为残缺不标；请明确选择。"},
    ],
    "cord_train_0182": [
        {"key": "bottom_torn", "bbox_px": [52, 672, 305, 708],
         "title": "底部撕口处残缺数字/星号行", "kind": "partial_line", "suggested_text": "",
         "crop_box": [0, 640, 360, 740],
         "description": "底部撕口切掉该行下半，仅上半截可见类似 '...2670833***' 的字符，无法可靠转写；建议按自然不可读保框 legible=false（text 留空）。请选择同意或指定其他处理。"},
    ],
}
