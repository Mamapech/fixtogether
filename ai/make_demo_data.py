import argparse
import math
import random
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SIZE = 256


def asphalt(rng):
    tone = rng.randint(70, 125)
    noise = np.random.default_rng(rng.randint(0, 10**9)).normal(0, rng.uniform(10, 22), (SIZE, SIZE, 1))
    base = np.clip(tone + noise + np.array([0, 0, rng.randint(-6, 6)]), 0, 255).astype(np.uint8)
    img = Image.fromarray(base).filter(ImageFilter.GaussianBlur(rng.uniform(0.4, 1.0)))
    draw = ImageDraw.Draw(img)
    if rng.random() < 0.45:
        x = rng.randint(30, SIZE - 30)
        color = rng.choice([(225, 225, 215), (220, 190, 60)])
        for y in range(-20, SIZE, 60):
            draw.rectangle([x - 4, y, x + 4, y + 34], fill=color)
    if rng.random() < 0.35:
        cx, cy, r = rng.randint(0, SIZE), rng.randint(0, SIZE), rng.randint(15, 40)
        draw.ellipse([cx - r, cy - r * 0.6, cx + r, cy + r * 0.6], fill=(tone - 25,) * 3)
    if rng.random() < 0.4:
        shade = Image.new("L", (SIZE, SIZE), 0)
        ImageDraw.Draw(shade).polygon([(0, rng.randint(0, SIZE)), (SIZE, rng.randint(0, SIZE)), (SIZE, SIZE), (0, SIZE)], fill=70)
        img = Image.composite(Image.new("RGB", (SIZE, SIZE), (20, 20, 25)), img, shade.filter(ImageFilter.GaussianBlur(8)))
    return img


def crack_line(draw, rng, x, y, angle, length, width, depth=0):
    for _ in range(length):
        angle += rng.uniform(-0.45, 0.45)
        nx, ny = x + math.cos(angle) * 4, y + math.sin(angle) * 4
        draw.line([x, y, nx, ny], fill=(rng.randint(15, 35),) * 3, width=width)
        x, y = nx, ny
        if depth < 2 and rng.random() < 0.06:
            crack_line(draw, rng, x, y, angle + rng.choice([-1, 1]) * rng.uniform(0.6, 1.3), length // 2, max(1, width - 1), depth + 1)


def add_crack(img, rng):
    draw = ImageDraw.Draw(img)
    for _ in range(rng.randint(1, 3)):
        crack_line(draw, rng, rng.randint(20, SIZE - 20), rng.randint(20, SIZE - 20), rng.uniform(0, 2 * math.pi), rng.randint(25, 60), rng.randint(2, 4))
    return img


def blob(rng, cx, cy, radius, points=14):
    out = []
    for i in range(points):
        a = 2 * math.pi * i / points
        r = radius * rng.uniform(0.7, 1.2)
        out.append((cx + math.cos(a) * r, cy + math.sin(a) * r * rng.uniform(0.55, 0.85)))
    return out


def add_pothole(img, rng):
    draw = ImageDraw.Draw(img)
    for _ in range(rng.randint(1, 2)):
        cx, cy, r = rng.randint(60, SIZE - 60), rng.randint(60, SIZE - 60), rng.randint(22, 55)
        draw.polygon(blob(rng, cx, cy, r + 5), fill=(rng.randint(120, 150),) * 3)
        draw.polygon(blob(rng, cx, cy, r), fill=(rng.randint(25, 45),) * 3)
        if rng.random() < 0.4:
            draw.polygon(blob(rng, cx, cy + 4, r * 0.6), fill=(60, 70, 85))
        for _ in range(rng.randint(5, 12)):
            px, py = cx + rng.uniform(-r, r), cy + rng.uniform(-r, r) * 0.6
            draw.ellipse([px - 3, py - 3, px + 3, py + 3], fill=(rng.randint(90, 140),) * 3)
    return img


def add_depression(img, rng):
    mask = Image.new("L", (SIZE, SIZE), 0)
    cx, cy, r = rng.randint(70, SIZE - 70), rng.randint(70, SIZE - 70), rng.randint(55, 95)
    ImageDraw.Draw(mask).polygon(blob(rng, cx, cy, r, 20), fill=rng.randint(90, 140))
    mask = mask.filter(ImageFilter.GaussianBlur(14))
    img = Image.composite(Image.new("RGB", (SIZE, SIZE), (25, 28, 35)), img, mask)
    if rng.random() < 0.5:
        water = Image.new("L", (SIZE, SIZE), 0)
        ImageDraw.Draw(water).polygon(blob(rng, cx, cy, r * 0.5, 16), fill=120)
        img = Image.composite(Image.new("RGB", (SIZE, SIZE), (110, 120, 135)), img, water.filter(ImageFilter.GaussianBlur(4)))
    draw = ImageDraw.Draw(img)
    for _ in range(rng.randint(2, 5)):
        a = rng.uniform(0, 2 * math.pi)
        draw.arc([cx - r, cy - r * 0.7, cx + r, cy + r * 0.7], math.degrees(a), math.degrees(a) + rng.randint(20, 60), fill=(30, 30, 30), width=2)
    return img


MAKERS = {
    "normal": lambda img, rng: img,
    "crack": add_crack,
    "pothole": add_pothole,
    "depression": add_depression,
}


def make_image(kind, rng):
    img = MAKERS[kind](asphalt(rng), rng)
    if rng.random() < 0.5:
        img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.3, 1.2)))
    return img


def main():
    parser = argparse.ArgumentParser(description="สร้างรูปถนนจำลองไว้ทดสอบว่า pipeline เทรนได้ (ไม่ใช่ข้อมูลจริง)")
    parser.add_argument("--out", default="data/demo")
    parser.add_argument("--per-class", type=int, default=150)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    rng = random.Random(args.seed)
    for kind in MAKERS:
        folder = Path(args.out) / kind
        folder.mkdir(parents=True, exist_ok=True)
        for i in range(args.per_class):
            make_image(kind, rng).save(folder / f"{kind}_{i:04d}.jpg", quality=90)
    print(f"สร้างรูปจำลอง {args.per_class * len(MAKERS)} รูปไว้ที่ {args.out}")


if __name__ == "__main__":
    main()
