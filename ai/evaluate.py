import argparse
from pathlib import Path

import torch
from torch.utils.data import DataLoader

from ai.data import RoadImages, eval_transform, list_images
from ai.metrics import confusion_matrix, print_report, summarize
from ai.model import load_checkpoint


def main():
    parser = argparse.ArgumentParser(description="วัดผลโมเดลกับโฟลเดอร์รูป (โฟลเดอร์ย่อย = ชื่อคลาส)")
    parser.add_argument("--data", required=True)
    parser.add_argument("--model", default="ai/weights/road_damage.pt")
    args = parser.parse_args()

    device = "cuda" if torch.cuda.is_available() else "cpu"
    net, classes, meta = load_checkpoint(args.model, device)
    print(f"model {meta.get('version')} classes {classes}")

    samples = []
    for folder in sorted(Path(args.data).iterdir()):
        if folder.is_dir() and folder.name in classes:
            samples += [(p, classes.index(folder.name)) for p in list_images(folder)]
    if not samples:
        raise SystemExit("ไม่เจอรูปที่ชื่อโฟลเดอร์ตรงกับคลาสของโมเดล")

    targets, preds = [], []
    with torch.no_grad():
        for images, labels in DataLoader(RoadImages(samples, eval_transform), batch_size=32):
            preds += net(images.to(device)).argmax(1).tolist()
            targets += labels.tolist()
    print_report(summarize(confusion_matrix(targets, preds, len(classes)), classes))


if __name__ == "__main__":
    main()
