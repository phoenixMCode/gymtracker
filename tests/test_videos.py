from io import BytesIO
from pathlib import Path

from app.videos import safe_upload_path, stream_upload


def test_stream_upload_cleans_partial_file_when_over_limit(tmp_path):
    destination = safe_upload_path(tmp_path, "clip.mp4")
    try:
        stream_upload(BytesIO(b"x" * 20), destination, max_bytes=10)
    except ValueError:
        pass
    assert not destination.exists()


def test_stream_upload_writes_generated_file(tmp_path):
    destination = safe_upload_path(tmp_path, "clip.MP4")
    size = stream_upload(BytesIO(b"video"), destination, max_bytes=100)
    assert size == 5
    assert destination.is_file()
