import random
from collections import Counter
from pathlib import Path

from PIL import Image
from torch.utils.data import Dataset
from torchvision import transforms

from ai.model import IMAGE_SIZE, MEAN, STD

IMAGE_TYPES = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}

train_transform = transforms.Compose([
    transforms.RandomResizedCrop(IMAGE_SIZE, scale=(0.6, 1.0)),
    transforms.RandomHorizontalFlip(),
    transforms.RandomRotation(10),
    transforms.ColorJitter(brightness=0.3, contrast=0.3, saturation=0.2),
    transforms.ToTensor(),
    transforms.Normalize(MEAN, STD),
])

eval_transform = transforms.Compose([
    transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
    transforms.ToTensor(),
    transforms.Normalize(MEAN, STD),
])


def list_images(folder):
    return sorted(p for p in Path(folder).rglob("*") if p.suffix.lower() in IMAGE_TYPES)


def find_classes(root):
    names = sorted(d.name for d in Path(root).iterdir() if d.is_dir() and list_images(d))
    if not names:
        raise SystemExit(f"ไม่เจอรูปใน {root} (ต้องเป็น {root}/<ชื่อคลาส>/*.jpg)")
    return names


def load_split(root, val_ratio=0.15, test_ratio=0.15, seed=42):
    root = Path(root)
    if (root / "train").is_dir():
        classes = find_classes(root / "train")
        parts = {}
        for part in ("train", "val", "test"):
            folder = root / part
            parts[part] = [(p, classes.index(c)) for c in classes for p in list_images(folder / c)] if folder.is_dir() else []
        return classes, parts

    classes = find_classes(root)
    rng = random.Random(seed)
    parts = {"train": [], "val": [], "test": []}
    for index, name in enumerate(classes):
        files = list_images(root / name)
        rng.shuffle(files)
        n_val = max(1, round(len(files) * val_ratio))
        n_test = max(1, round(len(files) * test_ratio))
        parts["val"] += [(p, index) for p in files[:n_val]]
        parts["test"] += [(p, index) for p in files[n_val:n_val + n_test]]
        parts["train"] += [(p, index) for p in files[n_val + n_test:]]
    return classes, parts


def class_counts(samples, n_classes):
    counts = Counter(label for _, label in samples)
    return [counts.get(i, 0) for i in range(n_classes)]


class RoadImages(Dataset):
    def __init__(self, samples, transform):
        self.samples = samples
        self.transform = transform

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, index):
        path, label = self.samples[index]
        with Image.open(path) as img:
            return self.transform(img.convert("RGB")), label
