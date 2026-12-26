import struct
from pathlib import Path


def generate_zaman_ico(output_path: Path):
    """Membuat ikon 64x64 RGBA berdesain heksagon emas ZAMAN QUANT AI v10.0."""
    w, h = 64, 64
    pixels = bytearray(w * h * 4)

    def set_px(x: int, y: int, r: int, g: int, b: int, a: int = 255):
        if 0 <= x < w and 0 <= y < h:
            row = (h - 1 - y)
            idx = (row * w + x) * 4
            pixels[idx] = b
            pixels[idx + 1] = g
            pixels[idx + 2] = r
            pixels[idx + 3] = a

    def draw_disc(cx: float, cy: float, radius: float, color):
        r2 = radius * radius
        for py in range(int(cy - radius - 1), int(cy + radius + 2)):
            for px in range(int(cx - radius - 1), int(cx + radius + 2)):
                if (px - cx) ** 2 + (py - cy) ** 2 <= r2:
                    set_px(px, py, *color)

    def draw_segment(x0: float, y0: float, x1: float, y1: float, thickness: float, color):
        steps = int(max(abs(x1 - x0), abs(y1 - y0)) * 2) + 1
        for i in range(steps + 1):
            t = i / max(1, steps)
            draw_disc(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, thickness / 2.0, color)

    gold_bright = (253, 224, 71, 255)
    gold_mid = (245, 158, 11, 255)
    cyan = (56, 189, 248, 255)
    green = (74, 222, 128, 255)

    for y in range(h):
        for x in range(w):
            dx = abs(x - 31.5)
            dy = abs(y - 31.5)
            if dx <= 28 and dy <= 28 and (dx + dy) <= 44:
                shade = int(12 + (y / h) * 14)
                set_px(x, y, shade, shade + 10, shade + 24, 255)
                if dx >= 25.5 or dy >= 25.5 or (dx + dy) >= 41.5:
                    set_px(x, y, *gold_mid)

    for y in range(14, 50):
        set_px(16, y, 34, 197, 94, 140)
        set_px(48, y, 56, 189, 248, 140)
    for y in range(22, 38):
        for x in range(14, 19):
            set_px(x, y, 34, 197, 94, 150)
    for y in range(20, 40):
        for x in range(46, 51):
            set_px(x, y, 56, 189, 248, 150)

    draw_segment(17, 19, 47, 19, 6.2, gold_bright)
    draw_segment(47, 19, 18, 45, 6.2, gold_mid)
    draw_segment(18, 45, 48, 45, 6.2, gold_bright)

    draw_segment(13, 41, 26, 32, 2.4, cyan)
    draw_segment(26, 32, 36, 35, 2.4, cyan)
    draw_segment(36, 35, 51, 18, 2.6, green)
    draw_disc(51, 18, 3.0, green)

    and_mask_row_bytes = ((w + 31) // 32) * 4
    and_mask = bytes(and_mask_row_bytes * h)
    dib_header = struct.pack(
        "<IIIHHIIIIII",
        40, w, h * 2, 1, 32, 0, len(pixels) + len(and_mask), 0, 0, 0, 0
    )
    image_data = dib_header + pixels + and_mask
    ico_header = struct.pack("<HHH", 0, 1, 1)
    dir_entry = struct.pack(
        "<BBBBHHII",
        w, h, 0, 0, 1, 32, len(image_data), 6 + 16
    )
    output_path.write_bytes(ico_header + dir_entry + image_data)


if __name__ == "__main__":
    out = Path(__file__).resolve().parent / "zaman_quant_ai.ico"
    generate_zaman_ico(out)
    print(f"[OK] Ikon berhasil dibuat: {out}")
