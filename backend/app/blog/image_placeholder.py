"""Tiny blur placeholders for blog preview images.

The placeholder is generated on demand from the stored image bytes and returned as
a small data URL. This keeps preview fast without exposing signed storage URLs.
"""

from __future__ import annotations

import base64
import io

from PIL import Image, ImageFilter


def blur_placeholder_data_url(content: bytes, *, size: int = 24) -> str | None:
    """Return a tiny blurred JPEG data URL, or None when bytes are invalid."""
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
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"