"""Render the supplied cord_train_0026 sample and its case-specific review windows.

These figures support visual inspection; they do not validate annotation coverage.
Input image and annotation bytes are never changed.
"""

import argparse
import json
import math
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.patches import Rectangle
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from receipt_b.io import read_json, sha256_file, write_json


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--image", required=True)
    parser.add_argument("--annotation", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()
    output = Path(args.out_dir)
    output.mkdir(parents=True, exist_ok=False)
    annotation = read_json(args.annotation)
    with Image.open(args.image) as opened:
        image = opened.convert("RGB")
    font_path = Path(r"C:\Windows\Fonts\msyh.ttc")
    font = FontProperties(fname=str(font_path)) if font_path.is_file() else FontProperties()
    lines = annotation["lines"]
    fig, ax = plt.subplots(figsize=(10, 14))
    ax.imshow(image)
    for number, line in enumerate(lines, 1):
        x1, y1, x2, y2 = line["bbox"]
        color = "#08783e" if line["legible"] else "#bf7313"
        ax.add_patch(Rectangle((x1, y1), x2 - x1, y2 - y1, fill=False, edgecolor=color, linewidth=1.3))
        ax.annotate(f"{number:02d}", (x1, y1), xytext=(-20, -3), textcoords="offset points",
                    color="white", fontsize=8, bbox={"facecolor": color, "edgecolor": "none", "pad": 1.5})
    ax.set_title(f"{Path(args.image).stem}：仅叠加 A 提供的{len(lines)}个框；数字对应逐框检查表",
                 fontproperties=font, fontsize=12)
    ax.set_xlabel("x / pixel")
    ax.set_ylabel("y / pixel")
    fig.tight_layout()
    fig.savefig(output / "supplied_boxes.png", dpi=170)
    plt.close(fig)
    rows = math.ceil(len(lines) / 2)
    fig, axes = plt.subplots(rows, 2, figsize=(16, rows * 2.1), squeeze=False)
    for index, ax in enumerate(axes.flat):
        if index >= len(lines):
            ax.axis("off")
            continue
        line = lines[index]
        x1, y1, x2, y2 = line["bbox"]
        left, top = max(0, math.floor(x1) - 6), max(0, math.floor(y1) - 6)
        right, bottom = min(image.width, math.ceil(x2) + 6), min(image.height, math.ceil(y2) + 6)
        ax.imshow(image.crop((left, top, right, bottom)), interpolation="nearest")
        ax.add_patch(Rectangle((x1 - left, y1 - top), x2 - x1, y2 - y1, fill=False,
                               edgecolor="#08783e", linewidth=1))
        ax.set_title(f"{index + 1:02d}  {line['line_id']}  |  JSON: {line['text']}\nbbox={line['bbox']}",
                     fontproperties=font, fontsize=10)
        ax.axis("off")
    fig.suptitle("原图逐框放大（绿框外增加6像素上下文，供检查裁切边界）", fontproperties=font, fontsize=14)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(output / "line_crops.png", dpi=150)
    plt.close(fig)
    # These are context views for human scope review, not supplied or corrected truth boxes.
    contexts = [(210, 175, 760, 655), (375, 680, 600, 737), (215, 1160, 590, 1280)]
    fig, axes = plt.subplots(3, 1, figsize=(11, 14), gridspec_kw={"height_ratios": [4, 1, 1.5]})
    for number, (ax, box) in enumerate(zip(axes, contexts), 1):
        ax.imshow(image.crop(box), interpolation="nearest")
        ax.set_title(f"未标注的脱敏上下文 {number}：{box}（审查窗口，不是真值框）", fontproperties=font, fontsize=11)
        ax.axis("off")
    fig.tight_layout()
    fig.savefig(output / "unannotated_context.png", dpi=150)
    plt.close(fig)
    result = {"image_sha256": sha256_file(args.image), "annotation_sha256": sha256_file(args.annotation),
              "original_dimensions": [image.width, image.height], "supplied_boxes": len(lines),
              "figures": ["supplied_boxes.png", "line_crops.png", "unannotated_context.png"],
              "scope": "Visual review plots only; no changes to input image, annotation or ground truth."}
    write_json(output / "render_record.json", result)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
