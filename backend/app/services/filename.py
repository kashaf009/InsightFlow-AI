"""Safe handling for user-provided upload filenames."""

import re
import unicodedata

_CONTROL_OR_SEPARATOR = re.compile(r"[\x00-\x1f\x7f\\/]+")
_UNSAFE_FILENAME = re.compile(r"[^A-Za-z0-9._ -]+")
_WHITESPACE = re.compile(r"\s+")
_MAX_FILENAME_LENGTH = 120


def sanitize_filename(filename: str | None, fallback_extension: str = ".csv") -> str:
    """Return a bounded display/storage filename with no path components.

    The original filename is untrusted metadata. This helper preserves a useful
    extension while removing control characters, path separators, hidden-file
    prefixes, and characters that are unsafe in a storage object key.
    """

    raw_name = unicodedata.normalize("NFKC", filename or "")
    raw_name = re.split(r"[\\/]", raw_name)[-1]
    raw_name = _CONTROL_OR_SEPARATOR.sub(" ", raw_name)
    raw_name = _WHITESPACE.sub(" ", raw_name).strip(" .")
    raw_name = _UNSAFE_FILENAME.sub("", raw_name)
    raw_name = raw_name.lstrip(".").strip(" .")

    extension = fallback_extension.lower()
    if not extension.startswith("."):
        extension = f".{extension}"

    if not raw_name:
        return f"upload{extension}"

    stem, dot, suffix = raw_name.rpartition(".")
    if not dot or not stem:
        stem = raw_name
        suffix = extension.removeprefix(".")
    else:
        suffix = suffix.lower()

    safe_stem = stem.strip(" .") or "upload"
    safe_name = f"{safe_stem}.{suffix}"
    if len(safe_name) > _MAX_FILENAME_LENGTH:
        safe_stem = safe_stem[: _MAX_FILENAME_LENGTH - len(suffix) - 1].rstrip(" .")
        safe_name = f"{safe_stem or 'upload'}.{suffix}"
    return safe_name
