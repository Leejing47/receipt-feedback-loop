"""One versioned IDR amount rule shared by every model and branch."""

import re
from decimal import Decimal, InvalidOperation

VERSION = "idr-total-v1"
AMOUNT = re.compile(r"(?<!\w)(?:Rp\.?\s*)?(\d[\d.,]*)(?!\w)", re.IGNORECASE)
TOTAL = re.compile(r"\b(?:grand\s+total|total\s+bayar|total|jumlah)\b", re.IGNORECASE)
EXCLUDE = re.compile(r"\b(?:sub\s*total|subtotal|total\s+(?:item|qty|quantity)|tax|discount|change)\b", re.IGNORECASE)


def normalize_amount(text):
    if text is None:
        return None
    value = re.sub(r"(?i)rp\.?|\s", "", str(text))
    if not re.fullmatch(r"\d[\d.,]*", value):
        return None
    if "." in value and "," in value:
        # The final separator is decimal only when followed by one/two digits.
        decimal_separator = "." if value.rfind(".") > value.rfind(",") else ","
        other_separator = "," if decimal_separator == "." else "."
        parts = value.split(decimal_separator)
        if len(parts) == 2 and len(parts[-1]) in (1, 2):
            value = parts[0].replace(other_separator, "") + "." + parts[1]
        else:
            return None
    elif "." in value or "," in value:
        separator = "." if "." in value else ","
        parts = value.split(separator)
        if len(parts) > 1 and all(len(part) == 3 for part in parts[1:]):
            value = "".join(parts)
        elif len(parts) == 2 and len(parts[1]) in (1, 2):
            value = parts[0] + "." + parts[1]
        else:
            return None
    try:
        return format(Decimal(value).quantize(Decimal("0.01")), "f")
    except InvalidOperation:
        return None


def extract_total(lines):
    ordered = sorted(lines, key=lambda line: (line["bbox"][1], line["bbox"][0]))
    choices = []
    for index, line in enumerate(ordered):
        text = line["text"]
        if EXCLUDE.search(text) or not TOTAL.search(text):
            continue
        match = TOTAL.search(text)
        amount_matches = list(AMOUNT.finditer(text[match.end():]))
        source = [line.get("line_id", str(index))]
        if not amount_matches:
            x1, y1, x2, y2 = line["bbox"]
            nearby = [candidate for candidate in ordered if candidate is not line
                      and candidate["bbox"][0] >= x2
                      and abs((candidate["bbox"][1] + candidate["bbox"][3] - y1 - y2) / 2) <= (y2 - y1) / 2
                      and re.fullmatch(r"\s*(?:Rp\.?\s*)?\d[\d.,]*\s*", candidate["text"], re.IGNORECASE)]
            if nearby:
                nearest = min(nearby, key=lambda item: item["bbox"][0])
                amount_matches = list(AMOUNT.finditer(nearest["text"]))
                source.append(nearest.get("line_id", ""))
        if amount_matches:
            amount = normalize_amount(amount_matches[-1].group(1))
            if amount is not None:
                priority = 2 if re.search(r"grand\s+total|total\s+bayar", text, re.IGNORECASE) else 1
                choices.append((priority, line["bbox"][1], amount, source))
    if not choices:
        return {"total_amount": None, "total_source_line_ids": [], "postprocess_version": VERSION}
    _, _, amount, source = max(choices, key=lambda choice: (choice[0], choice[1]))
    return {"total_amount": amount, "total_source_line_ids": source, "postprocess_version": VERSION}
