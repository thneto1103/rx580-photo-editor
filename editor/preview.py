"""A visible stand-in result used when sd-cli is not installed on this PC."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance


def render_preview(
    operation: str,
    source: Path,
    mask: Path | None,
    output: Path,
    label: str,
) -> None:
    """Tint the masked area so a finished job is obvious in the page."""
    image = Image.open(source).convert("RGB")
    if operation == "upscale":
        image = image.resize((image.width * 2, image.height * 2), Image.Resampling.LANCZOS)
    else:
        image = ImageEnhance.Contrast(image).enhance(1.08)
        image = ImageEnhance.Color(image).enhance(1.12)
    painted = image.copy()
    if mask is not None and mask.is_file() and operation in {"scene", "body", "face"}:
        mask_image = Image.open(mask).convert("L").resize(image.size)
        warm = Image.new("RGB", image.size, (196, 122, 74))
        painted = Image.composite(Image.blend(image, warm, 0.45), image, mask_image)
    draw = ImageDraw.Draw(painted)
    draw.rectangle((12, 12, 220, 40), fill=(22, 20, 17))
    draw.text((20, 18), label[:28], fill=(243, 234, 220))
    output.parent.mkdir(parents=True, exist_ok=True)
    painted.save(output, format="PNG")
