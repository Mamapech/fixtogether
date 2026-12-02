import random
import sys
from pathlib import Path

from PIL import ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ai.make_demo_data import add_crack, add_depression, add_pothole, asphalt

OUT = Path(__file__).resolve().parent.parent / "app" / "static" / "samples"


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = random.Random(2026)
    for name, maker in (("pothole", add_pothole), ("crack", add_crack), ("depression", add_depression)):
        img = maker(asphalt(rng), rng).resize((512, 512))
        img.save(OUT / f"{name}.jpg", quality=90)
    smooth = asphalt(random.Random(5)).resize((512, 512)).filter(ImageFilter.GaussianBlur(1.5))
    smooth.save(OUT / "repaired.jpg", quality=90)
    print(f"saved samples to {OUT}")


if __name__ == "__main__":
    main()
