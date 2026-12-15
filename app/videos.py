from pathlib import Path
import mimetypes
import shutil
import uuid

ALLOWED_VIDEO_TYPES = {"video/mp4", "video/quicktime"}


def safe_upload_path(media_root: Path, filename: str) -> Path:
    suffix = Path(filename).suffix.lower()
    if suffix not in {".mp4", ".mov", ".m4v"}:
        raise ValueError("Unsupported video extension")
    media_root.mkdir(parents=True, exist_ok=True)
    return media_root / f"{uuid.uuid4().hex}{suffix}"


def media_type(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def stream_upload(source, destination: Path, max_bytes: int) -> int:
    size = 0
    try:
        with destination.open("xb") as output:
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > max_bytes:
                    raise ValueError("Video exceeds configured upload limit")
                output.write(chunk)
        return size
    except BaseException:
        destination.unlink(missing_ok=True)
        raise
