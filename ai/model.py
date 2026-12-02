import torch
from torch import nn
from torchvision import models

IMAGE_SIZE = 224
MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def build_model(num_classes, pretrained=True):
    net = None
    if pretrained:
        try:
            net = models.resnet18(weights=models.ResNet18_Weights.IMAGENET1K_V1)
        except Exception as error:
            print(f"โหลด weights ของ ImageNet ไม่ได้ ({error}) จะเทรนจากศูนย์แทน")
    if net is None:
        net = models.resnet18(weights=None)
    net.fc = nn.Sequential(nn.Dropout(0.3), nn.Linear(net.fc.in_features, num_classes))
    return net


def train_only(net, prefixes):
    for name, param in net.named_parameters():
        param.requires_grad = name.startswith(prefixes)


def save_checkpoint(path, net, classes, meta):
    path.parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": net.state_dict(), "classes": list(classes), "meta": meta}, path)


def load_checkpoint(path, device="cpu"):
    data = torch.load(path, map_location=device)
    net = build_model(len(data["classes"]), pretrained=False)
    net.load_state_dict(data["state_dict"])
    net.to(device).eval()
    return net, data["classes"], data.get("meta", {})
