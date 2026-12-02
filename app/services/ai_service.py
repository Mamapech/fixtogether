import json
import logging
import threading

from PIL import Image

from app.config import CONFIDENCE_THRESHOLD, MODEL_PATH
from app.services.storage import path_of, save_image

log = logging.getLogger("fixtogether.ai")

_lock = threading.Lock()
_analyzer = None
_load_error = None


def get_analyzer():
    global _analyzer, _load_error
    if _analyzer is not None:
        return _analyzer
    with _lock:
        if _analyzer is None:
            if not MODEL_PATH.exists():
                _load_error = f"ยังไม่มีไฟล์โมเดลที่ {MODEL_PATH} ให้เทรนก่อนด้วย python -m ai.train"
                return None
            from ai.analyzer import DamageAnalyzer
            _analyzer = DamageAnalyzer(MODEL_PATH, CONFIDENCE_THRESHOLD)
            _load_error = None
            log.info("loaded model %s classes=%s", _analyzer.version, _analyzer.classes)
    return _analyzer


def model_status():
    analyzer = get_analyzer()
    if analyzer is None:
        return {"ready": False, "message": _load_error}
    return {"ready": True, "version": analyzer.version, "classes": analyzer.classes, "threshold": analyzer.threshold}


def analyze_image(img):
    analyzer = get_analyzer()
    if analyzer is None:
        return None
    with _lock:
        return analyzer.analyze(img)


def analyze_case(conn, case_id, image_url):
    with Image.open(path_of(image_url)) as img:
        result = analyze_image(img)
    if result is None:
        return None
    heatmap_url = save_image(result.heatmap, "heat") if result.heatmap else None
    conn.execute(
        """
        INSERT INTO ai_reports (case_id, model_version, is_damaged, damage_type, severity_level, damage_area_ratio,
                                estimated_budget, estimated_duration, confidence_score, needs_review, description,
                                recommendation, probabilities, heatmap_image)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """,
        (
            case_id, result.model_version, result.is_damaged, result.damage_type, result.severity, result.area_ratio,
            result.estimated_budget, result.estimated_days, result.confidence, result.needs_review, result.description,
            result.recommendation, json.dumps(result.probabilities), heatmap_url,
        ),
    )
    return result
