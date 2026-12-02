import uuid
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import MAX_UPLOAD_MB, UPLOAD_DIR

AUDIO_TYPES = {".webm", ".m4a", ".mp3", ".wav", ".ogg", ".aac"}
MAX_BYTES = MAX_UPLOAD_MB * 1024 * 1024


class UploadError(Exception):
    pass


def read_limited(upload):
    data = upload.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise UploadError(f"ไฟล์ใหญ่เกิน {MAX_UPLOAD_MB} MB")
    return data


def open_image(data):
    try:
        img = Image.open(BytesIO(data))
        img = ImageOps.exif_transpose(img)
        return img.convert("RGB")
    except (UnidentifiedImageError, OSError):
        raise UploadError("ไฟล์ที่ส่งมาไม่ใช่รูปภาพ")


def save_image(img, prefix):
    img = img.copy()
    img.thumbnail((1600, 1600))
    name = f"{prefix}_{uuid.uuid4().hex[:12]}.jpg"
    img.save(UPLOAD_DIR / name, "JPEG", quality=88)
    return f"/uploads/{name}"


def save_upload_image(upload, prefix):
    if not upload or not upload.filename:
        return None, None
    img = open_image(read_limited(upload))
    return img, save_image(img, prefix)


def save_audio(upload):
    if not upload or not upload.filename:
        return None
    suffix = "." + upload.filename.rsplit(".", 1)[-1].lower() if "." in upload.filename else ""
    if suffix not in AUDIO_TYPES:
        raise UploadError("รองรับไฟล์เสียง webm, m4a, mp3, wav, ogg, aac")
    data = read_limited(upload)
    name = f"voice_{uuid.uuid4().hex[:12]}{suffix}"
    (UPLOAD_DIR / name).write_bytes(data)
    return f"/uploads/{name}"


def path_of(url):
    return UPLOAD_DIR / url.rsplit("/", 1)[-1]
