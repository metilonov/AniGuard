from __future__ import annotations

from io import BytesIO

from PIL import Image, UnidentifiedImageError


MAX_IMAGE_PIXELS = 25_000_000
MAX_DIMENSION = 4096
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS


def sanitize_image_bytes(content: bytes, *, max_bytes: int) -> tuple[bytes, str]:
    """Проверяет реальные пиксели и заново кодирует изображение без метаданных/полиглотов."""
    if not content:
        raise ValueError("Файл пуст")
    if len(content) > int(max_bytes):
        raise ValueError("Изображение превышает допустимый размер")

    try:
        with Image.open(BytesIO(content), formats=("JPEG", "PNG", "WEBP")) as probe:
            if (probe.format or "").upper() not in ALLOWED_FORMATS:
                raise ValueError("Разрешены только JPG, PNG и WEBP")
            if getattr(probe, "is_animated", False):
                raise ValueError("Анимированные изображения здесь не поддерживаются")
            width, height = probe.size
            if width <= 0 or height <= 0 or width * height > MAX_IMAGE_PIXELS:
                raise ValueError("Слишком большое разрешение изображения")
            probe.verify()

        with Image.open(BytesIO(content), formats=("JPEG", "PNG", "WEBP")) as image:
            image.load()
            if image.width > MAX_DIMENSION or image.height > MAX_DIMENSION:
                image.thumbnail((MAX_DIMENSION, MAX_DIMENSION), Image.Resampling.LANCZOS)
            if image.mode not in {"RGB", "RGBA"}:
                image = image.convert("RGBA" if "A" in image.getbands() else "RGB")
            # WEBP удаляет исходные EXIF/XMP/ICC и не сохраняет возможный хвост файла.
            output = BytesIO()
            image.save(output, format="WEBP", quality=90, method=6, exif=b"", xmp=b"")
            safe = output.getvalue()
            if not safe:
                raise ValueError("Не удалось обработать изображение")
            return safe, ".webp"
    except Image.DecompressionBombError as exc:
        raise ValueError("Разрешение изображения превышает безопасный предел") from exc
    except (UnidentifiedImageError, OSError) as exc:
        raise ValueError("Файл не является корректным изображением") from exc
