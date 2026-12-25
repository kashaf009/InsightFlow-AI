"""Tiny blur placeholders for blog preview images.

Placeholders are generated at image-store time (sidecar file) for fast preview
responses, with on-demand generation as a fallback for legacy images.
"""

from __future__ import annotations

import base64
import io

from PIL import Image, ImageFilter


def blur_placeholder_jpeg_bytes(content: bytes, *, size: int = 24) -> bytes | None:
    """Return tiny blurred JPEG bytes, or None when bytes are invalid."""
    if not content:
        return None
    try:
        with Image.open(io.BytesIO(content)) as image:
            image = image.convert("RGB")
            image.thumbnail((size, size))
            image = image.filter(ImageFilter.GaussianBlur(radius=1))
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=35, optimize=True)
    except OSError:
        return None
    return buffer.getvalue()


def blur_placeholder_data_url(content: bytes, *, size: int = 24) -> str | None:
    """Return a tiny blurred JPEG data URL, or None when bytes are invalid."""
    raw = blur_placeholder_jpeg_bytes(content, size=size)
    if raw is None:
        return None
    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"
