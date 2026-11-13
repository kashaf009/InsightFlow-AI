"""The Deep Current data spectrum: one deterministic accent per chart.

Surfaces stay navy. Colour is granted only to data marks and a thin card rim,
so the theme reads unchanged while every visualisation is still distinguishable.
The accent is assigned server-side and stored on each chart specification; the
frontend never guesses or cycles colours on its own.
"""

from __future__ import annotations

from collections.abc import Iterable

# C1..C6 neutral hues, C7 emphasis, C8 negative/risk. Order matters: it is the
# order charts receive accents, so a reload always reproduces the same layout.
SPECTRUM: tuple[str, ...] = (
    "#38bdf8",
    "#7dd3fc",
    "#a5b4fc",
    "#c4b5fd",
    "#67e8f9",
    "#5eead4",
    "#fcd34d",
    "#fb7185",
)
NEUTRAL_SLOTS: tuple[str, ...] = SPECTRUM[:6]
EMPHASIS = "#fcd34d"
NEGATIVE = "#fb7185"
POSITIVE = "#34d399"
FLAT = "#93aac8"
UNAVAILABLE = "#7f9ab9"
SURFACE = "#071733"

HEX_LENGTH = 7


def _channels(color: str) -> tuple[int, int, int]:
    if len(color) != HEX_LENGTH or not color.startswith("#"):
        raise ValueError(f"expected a #rrggbb colour, received {color!r}")
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _to_hex(channels: tuple[float, float, float]) -> str:
    return "#" + "".join(f"{round(max(0, min(255, value))):02x}" for value in channels)


def tint(color: str, ratio: float, *, base: str = SURFACE) -> str:
    """Blend ``color`` toward the card surface by ``ratio`` (0..1)."""

    if not 0 <= ratio <= 1:
        raise ValueError("ratio must be between 0 and 1")
    fg = _channels(color)
    bg = _channels(base)
    return _to_hex(tuple(fg[i] * (1 - ratio) + bg[i] * ratio for i in range(3)))


def _linear(channel: int) -> float:
    value = channel / 255
    return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4


def luminance(color: str) -> float:
    red, green, blue = _channels(color)
    return (
        0.2126 * _linear(red)
        + 0.7152 * _linear(green)
        + 0.0722 * _linear(blue)
    )


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG contrast ratio between two hex colours."""

    light, dark = sorted((luminance(foreground), luminance(background)), reverse=True)
    return (light + 0.05) / (dark + 0.05)


def is_contrast_safe(color: str, *, background: str = SURFACE, minimum: float = 3.0) -> bool:
    return contrast_ratio(color, background) >= minimum


class AccentAssigner:
    """Hand a different neutral accent to each chart in presentation order.

    Warm hues are reserved for genuine emphasis/negative charts. Once six neutral
    charts exist the slots repeat; charts are then separated by dash pattern and
    tint rather than by inventing a new hue.
    """

    def __init__(self) -> None:
        self._neutral_index = 0
        self._assigned: list[str] = []

    def assign(self, *, purpose: str = "neutral") -> str:
        if purpose == "negative":
            color = NEGATIVE
        elif purpose == "emphasis":
            color = EMPHASIS
        else:
            color = NEUTRAL_SLOTS[self._neutral_index % len(NEUTRAL_SLOTS)]
            self._neutral_index += 1
        self._assigned.append(color)
        return color

    @property
    def assigned(self) -> tuple[str, ...]:
        return tuple(self._assigned)


def distinct_accents(colors: Iterable[str]) -> bool:
    """True when no colour value repeats (used by the presentation sanity gate)."""

    values = list(colors)
    return len(values) == len(set(values))


def series_palette(accent: str, count: int) -> list[str]:
    """Tints of the chart's own accent for extra series inside one chart."""

    ratios = (0.0, 0.28, 0.52, 0.68)
    return [tint(accent, ratio) for ratio in ratios[: max(1, count)]]
