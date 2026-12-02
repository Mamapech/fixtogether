import argparse
import json
import random
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torch.utils.data import DataLoader

from ai.data import RoadImages, class_counts, eval_transform, load_split, train_transform
from ai.metrics import confusion_matrix, print_report, summarize
from ai.model import build_model, load_checkpoint, save_checkpoint, train_only


def parse_args():
    parser = argparse.ArgumentParser(description="เทรนโมเดลแยกประเภทความเสียหายของถนน")
    parser.add_argument("--data", default="data/road_damage")
    parser.add_argument("--out", default="ai/weights/road_damage.pt")
    parser.add_argument("--epochs", type=int, default=15)
    parser.add_argument("--head-epochs", type=int, default=3)
    parser.add_argument("--batch", type=int, default=32)
    parser.add_argument("--lr", type=float, default=1e-3)
    parser.add_argument("--patience", type=int, default=4)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--no-pretrained", action="store_true")
    return parser.parse_args()


def seed_everything(seed):
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)


def run_epoch(net, loader, loss_fn, device, optimizer=None):
    training = optimizer is not None
    net.train(training)
    total_loss, correct, seen = 0.0, 0, 0
    targets, preds = [], []
    with torch.set_grad_enabled(training):
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)
            logits = net(images)
            loss = loss_fn(logits, labels)
            if training:
                optimizer.zero_grad()
                loss.backward()
                optimizer.step()
            guess = logits.argmax(1)
            total_loss += loss.item() * len(labels)
            correct += (guess == labels).sum().item()
            seen += len(labels)
            targets += labels.tolist()
            preds += guess.tolist()
    return total_loss / seen, correct / seen, targets, preds


def make_optimizer(net, lr):
    return torch.optim.AdamW([p for p in net.parameters() if p.requires_grad], lr=lr, weight_decay=1e-4)


def main():
    args = parse_args()
    seed_everything(args.seed)
    device = "cuda" if torch.cuda.is_available() else "cpu"

    classes, parts = load_split(args.data, seed=args.seed)
    counts = class_counts(parts["train"], len(classes))
    print(f"classes: {classes}")
    print(f"train {len(parts['train'])} / val {len(parts['val'])} / test {len(parts['test'])} รูป, ใช้ {device}")
    print("จำนวนรูปเทรนต่อคลาส:", dict(zip(classes, counts)))

    weights = torch.tensor([sum(counts) / (len(classes) * max(c, 1)) for c in counts], dtype=torch.float)
    loss_fn = nn.CrossEntropyLoss(weight=weights.to(device), label_smoothing=0.05)

    train_loader = DataLoader(RoadImages(parts["train"], train_transform), batch_size=args.batch, shuffle=True, num_workers=args.workers)
    val_loader = DataLoader(RoadImages(parts["val"], eval_transform), batch_size=args.batch, num_workers=args.workers)

    pretrained = not args.no_pretrained
    net = build_model(len(classes), pretrained=pretrained).to(device)

    if pretrained:
        train_only(net, ("fc.",))
    optimizer = make_optimizer(net, args.lr)

    best_acc, best_loss, bad_epochs = -1.0, float("inf"), 0
    history = []
    out = Path(args.out)

    for epoch in range(1, args.epochs + 1):
        if pretrained and epoch == args.head_epochs + 1:
            train_only(net, ("layer3.", "layer4.", "fc."))
            optimizer = make_optimizer(net, args.lr / 10)
            print("-- ปลดล็อก layer3, layer4 มาเทรนต่อด้วย learning rate ที่ต่ำลง --")

        start = time.time()
        train_loss, train_acc, _, _ = run_epoch(net, train_loader, loss_fn, device, optimizer)
        val_loss, val_acc, _, _ = run_epoch(net, val_loader, loss_fn, device)
        history.append({"epoch": epoch, "train_loss": train_loss, "train_acc": train_acc, "val_loss": val_loss, "val_acc": val_acc})
        print(f"epoch {epoch:2d}  train loss {train_loss:.3f} acc {train_acc:.3f}  |  val loss {val_loss:.3f} acc {val_acc:.3f}  ({time.time() - start:.0f}s)")

        if val_acc > best_acc or (val_acc == best_acc and val_loss < best_loss):
            best_acc, best_loss, bad_epochs = val_acc, val_loss, 0
            meta = {
                "version": f"resnet18-{datetime.now():%Y%m%d}",
                "trained_at": datetime.now().isoformat(timespec="seconds"),
                "epoch": epoch,
                "val_acc": val_acc,
                "pretrained": pretrained,
                "train_counts": dict(zip(classes, counts)),
            }
            save_checkpoint(out, net, classes, meta)
        else:
            bad_epochs += 1
            if bad_epochs >= args.patience:
                print(f"val accuracy ไม่ดีขึ้น {args.patience} รอบติด หยุดเทรน")
                break

    print(f"\nโมเดลที่ดีที่สุด: val acc {best_acc:.3f} บันทึกไว้ที่ {out}")

    result = None
    if parts["test"]:
        net, classes, _ = load_checkpoint(out, device)
        test_loader = DataLoader(RoadImages(parts["test"], eval_transform), batch_size=args.batch, num_workers=args.workers)
        _, _, targets, preds = run_epoch(net, test_loader, loss_fn, device)
        result = summarize(confusion_matrix(targets, preds, len(classes)), classes)
        print("\nผลกับ test set (รูปที่โมเดลไม่เคยเห็นตอนเทรน)")
        print_report(result)

    report_path = out.with_suffix(".json")
    report_path.write_text(json.dumps({"history": history, "test": result}, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"\nบันทึกประวัติการเทรนไว้ที่ {report_path}")


if __name__ == "__main__":
    main()
