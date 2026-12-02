import base64
from io import BytesIO

from fastapi import APIRouter, Depends, File, UploadFile
from fastapi.responses import JSONResponse

from app.security import any_user
from app.services import ai_service
from app.services.storage import UploadError, open_image, read_limited

router = APIRouter(prefix="/api")


@router.get("/model")
def model_info():
    return ai_service.model_status()


@router.post("/analyze")
def analyze(image: UploadFile = File(...), user=Depends(any_user)):
    try:
        img = open_image(read_limited(image))
    except UploadError as error:
        return JSONResponse({"error": str(error)}, status_code=400)
    result = ai_service.analyze_image(img)
    if result is None:
        return JSONResponse({"error": ai_service.model_status()["message"]}, status_code=503)
    data = result.to_dict()
    if result.heatmap:
        buffer = BytesIO()
        result.heatmap.save(buffer, "JPEG", quality=80)
        data["heatmap"] = "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode()
    return data
