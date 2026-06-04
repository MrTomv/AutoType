# -*- coding: utf-8 -*-
"""
生成 AutoType 的应用图标（多分辨率 .ico）。
设计：圆角靛蓝底 + 白色粗体 "T" + 下方右指箭头，
寓意"把文本输出到别处"。
运行：python make_icon.py
产出：icon.ico（同目录）
"""

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).parent / "icon.ico"
SIZE = 256  # 主画布尺寸；PIL 会自动降采样到 16/32/48/64/128


def find_bold_font(px: int) -> ImageFont.FreeTypeFont:
    for name in ("arialbd.ttf", "seguibl.ttf", "segoeuib.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, px)
        except OSError:
            continue
    return ImageFont.load_default()


def draw_icon(size: int = SIZE) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # 1. 圆角靛蓝背景
    bg = (63, 81, 181, 255)          # Material Indigo 500
    bg_dark = (48, 63, 159, 255)     # Indigo 700（轻微渐变感不易做，统一色更稳）
    radius = int(size * 0.18)
    d.rounded_rectangle([0, 0, size - 1, size - 1], radius=radius, fill=bg)

    # 2. 居中粗体 "T"
    font = find_bold_font(int(size * 0.62))
    text = "T"
    bbox = d.textbbox((0, 0), text, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (size - tw) // 2 - bbox[0]
    ty = int(size * 0.10) - bbox[1]
    d.text((tx, ty), text, fill=(255, 255, 255, 255), font=font)

    # 3. 下方右指箭头（表示"输出到别处"）
    arrow_y = int(size * 0.80)
    x0 = int(size * 0.22)
    x1 = int(size * 0.70)
    thickness = max(2, int(size * 0.045))
    d.line([(x0, arrow_y), (x1, arrow_y)], fill="white", width=thickness)
    head = int(size * 0.10)
    d.polygon(
        [
            (x1, arrow_y - head),
            (x1 + head, arrow_y),
            (x1, arrow_y + head),
        ],
        fill="white",
    )

    # 4. 给背景加一点暗角，让"T"更突出（非常轻）
    overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    od.rounded_rectangle(
        [0, 0, size - 1, size - 1],
        radius=radius,
        outline=bg_dark,
        width=max(1, int(size * 0.012)),
    )
    img = Image.alpha_composite(img, overlay)

    return img


def main() -> None:
    base = draw_icon(SIZE)
    # ICO 多分辨率：让任务栏、文件资源管理器各种大小都好看
    sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    base.save(OUT, format="ICO", sizes=sizes)
    print(f"OK -> {OUT}  ({OUT.stat().st_size} bytes)")

    # 同时导出 PNG（README 引用，GitHub 渲染兼容性最好）
    png_out = OUT.with_name("icon.png")
    base.save(png_out, format="PNG")
    print(f"OK -> {png_out}  ({png_out.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
