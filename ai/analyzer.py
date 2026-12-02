from dataclasses import asdict, dataclass, field

import numpy as np
import torch
from PIL import Image

from ai.data import eval_transform
from ai.estimate import estimate_repair, recommendation_for, severity_from_area
from ai.gradcam import GradCam
from ai.labels import NORMAL, damage_label, severity_label
from ai.model import load_checkpoint

HEAT_CUTOFF = 0.5


@dataclass
class Analysis:
    model_version: str
    is_damaged: bool
    damage_type: str
    damage_label: str
    severity: str
    severity_label: str
    confidence: float
    damage_probability: float
    area_ratio: float
    estimated_budget: float
    estimated_days: int
    needs_review: bool
    description: str
    recommendation: str
    probabilities: dict = field(default_factory=dict)
    heatmap: Image.Image | None = None

    def to_dict(self):
        data = asdict(self)
        data.pop("heatmap")
        return data


def where_in_photo(mask):
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return "กลางภาพ"
    h, w = mask.shape
    col = ["ด้านซ้าย", "ตรงกลาง", "ด้านขวา"][min(int(xs.mean() / w * 3), 2)]
    row = ["ส่วนบน", "ส่วนกลาง", "ส่วนล่าง"][min(int(ys.mean() / h * 3), 2)]
    if col == "ตรงกลาง" and row == "ส่วนกลาง":
        return "กลางภาพ"
    return f"{row}{col}ของภาพ"


def overlay_heatmap(image, cam):
    image = image.convert("RGB")
    image.thumbnail((640, 640))
    heat = Image.fromarray((cam * 255).astype(np.uint8)).resize(image.size, Image.BILINEAR)
    heat = np.asarray(heat, dtype=np.float32) / 255
    color = np.zeros((*heat.shape, 3), dtype=np.float32)
    color[..., 0] = np.clip(heat * 2, 0, 1)
    color[..., 1] = np.clip(heat * 2 - 1, 0, 1) * 0.8
    alpha = (heat * 0.55)[..., None]
    base = np.asarray(image, dtype=np.float32) / 255
    mixed = base * (1 - alpha) + color * alpha
    return Image.fromarray((mixed * 255).astype(np.uint8))


class DamageAnalyzer:
    def __init__(self, model_path, threshold=0.6, device=None):
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.net, self.classes, self.meta = load_checkpoint(model_path, self.device)
        self.threshold = threshold
        self.version = self.meta.get("version", "resnet18")
        self.normal_index = self.classes.index(NORMAL) if NORMAL in self.classes else None
        self.damage_indexes = [i for i in range(len(self.classes)) if i != self.normal_index]
        self.cam = GradCam(self.net, self.net.layer4)

    def best_damage_class(self, logits):
        scores = logits[self.damage_indexes]
        return self.damage_indexes[int(scores.argmax())]

    def analyze(self, image):
        tensor = eval_transform(image.convert("RGB")).unsqueeze(0).to(self.device)
        logits, damage_index, cam = self.cam.run(tensor, lambda out: self.best_damage_class(out[0]))
        probs = torch.softmax(logits, dim=0).cpu().numpy()
        probabilities = {name: round(float(p), 4) for name, p in zip(self.classes, probs)}

        p_normal = float(probs[self.normal_index]) if self.normal_index is not None else 0.0
        p_damage = 1.0 - p_normal
        is_damaged = p_damage >= 0.5
        confidence = p_damage if is_damaged else p_normal
        needs_review = confidence < self.threshold

        if not is_damaged:
            return Analysis(
                model_version=self.version,
                is_damaged=False,
                damage_type=NORMAL,
                damage_label=damage_label(NORMAL),
                severity="none",
                severity_label=severity_label("none"),
                confidence=round(confidence, 4),
                damage_probability=round(p_damage, 4),
                area_ratio=0.0,
                estimated_budget=0.0,
                estimated_days=0,
                needs_review=needs_review,
                description=self.describe_normal(confidence, needs_review),
                recommendation="ไม่ต้องซ่อม หากประชาชนยืนยันว่ามีปัญหาให้เจ้าหน้าที่ลงตรวจสอบ",
                probabilities=probabilities,
            )

        damage_type = self.classes[damage_index]
        mask = cam >= HEAT_CUTOFF
        area_ratio = float(mask.mean())
        severity = severity_from_area(damage_type, area_ratio)
        budget, days = estimate_repair(damage_type, severity, area_ratio)
        type_share = float(probs[damage_index]) / p_damage if p_damage else 0.0

        return Analysis(
            model_version=self.version,
            is_damaged=True,
            damage_type=damage_type,
            damage_label=damage_label(damage_type),
            severity=severity,
            severity_label=severity_label(severity),
            confidence=round(confidence, 4),
            damage_probability=round(p_damage, 4),
            area_ratio=round(area_ratio, 4),
            estimated_budget=budget,
            estimated_days=days,
            needs_review=needs_review,
            description=self.describe_damage(damage_type, severity, area_ratio, where_in_photo(mask), confidence, type_share, needs_review),
            recommendation=recommendation_for(damage_type, severity),
            probabilities=probabilities,
            heatmap=overlay_heatmap(image, cam),
        )

    def describe_normal(self, confidence, needs_review):
        text = f"ไม่พบความเสียหายบนผิวถนน (มั่นใจ {confidence:.0%})"
        if needs_review:
            text += " แต่ความมั่นใจยังต่ำ ควรให้เจ้าหน้าที่ดูรูปอีกครั้ง"
        return text

    def describe_damage(self, damage_type, severity, area_ratio, place, confidence, type_share, needs_review):
        text = (
            f"พบ{damage_label(damage_type)} บริเวณ{place} "
            f"กินพื้นที่ประมาณ {area_ratio:.0%} ของภาพ ความรุนแรงระดับ{severity_label(severity)} "
            f"(มั่นใจว่าเสียหาย {confidence:.0%})"
        )
        if type_share < 0.6:
            text += " ประเภทความเสียหายยังก้ำกึ่งกับแบบอื่น"
        if needs_review:
            text += " ความมั่นใจต่ำกว่าเกณฑ์ ควรให้เจ้าหน้าที่ตรวจซ้ำ"
        return text
