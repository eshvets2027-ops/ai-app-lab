"""Підготовка зображення до надсилання моделі.

Файл, який надіслав користувач, — недовірені байти: це може бути не
зображення, зображення завбільшки 40 мегапікселів, фото, повернуте на
бік (орієнтація записана в EXIF, а не в пікселях), або знімок 300 × 200,
на якому цифр не розібрати. Модуль вирішує, що з цього можна віддати
моделі і в якому вигляді. Про модель він не знає: повертає підготовлені
байти й відомості про них, а як вкласти їх у запит — справа `app/llm.py`.

Функція `prepare` — заготовка. Рішення з розділу 2 практичної роботи:

* що вважати неприйнятним файлом і яку помилку повернути: не
  зображення, порожній файл, завеликий файл, завеликий у пікселях;
* чи враховувати орієнтацію з EXIF (фото з телефона);
* до якого розміру зменшувати і чи зменшувати взагалі — ціна зображення
  в токенах росте з роздільністю, а дрібний шрифт зі зменшенням
  зливається;
* у якому форматі надсилати: PNG без втрат чи JPEG, який менший;
* чи відсіювати завідомо непридатні знімки ще до моделі (надто малі,
  надто розмиті) — і що тоді сказати користувачеві.
"""


import os
from io import BytesIO
from dataclasses import dataclass

from dotenv import load_dotenv
from PIL import Image, ImageOps, UnidentifiedImageError


load_dotenv()

UPLOAD_MAX_BYTES = int(
    float(os.getenv("UPLOAD_MAX_MB", "10")) * 1024 * 1024
)

IMAGE_MAX_SIDE = int(
    os.getenv("IMAGE_MAX_SIDE", "1800")
)

MIN_IMAGE_SIDE = int(
    os.getenv("IMAGE_MIN_SIDE", "300")
)

MAX_PIXELS = 40_000_000


class ImageError(Exception):
    """Image cannot be processed."""


@dataclass
class PreparedImage:
    data: bytes
    mime: str
    original: dict
    sent: dict


def prepare(content: bytes) -> PreparedImage:
    """Validate and prepare an uploaded image."""

    if not content:
        raise ImageError("Файл порожній.")

    if len(content) > UPLOAD_MAX_BYTES:
        raise ImageError(
            f"Файл завеликий. Максимальний розмір: "
            f"{UPLOAD_MAX_BYTES // (1024 * 1024)} МБ."
        )

    try:
        image = Image.open(BytesIO(content))
        image.verify()

        image = Image.open(BytesIO(content))

    except (UnidentifiedImageError, OSError, ValueError):
        raise ImageError(
            "Завантажений файл не є підтримуваним зображенням."
        )

    if image.format not in ("PNG", "JPEG", "WEBP"):
        raise ImageError(
            "Підтримуються лише PNG, JPEG та WEBP."
        )

    width, height = image.size

    if width <= 0 or height <= 0:
        raise ImageError("Некоректні розміри зображення.")

    if width * height > MAX_PIXELS:
        raise ImageError(
            "Зображення має надто велику роздільність."
        )

    original = {
        "width": width,
        "height": height,
        "bytes": len(content)
    }

    # Apply EXIF orientation.
    image = ImageOps.exif_transpose(image)

    image = image.convert("RGB")

    width, height = image.size

    if min(width, height) < MIN_IMAGE_SIDE:
        raise ImageError(
            "Зображення має надто низьку роздільність. "
            "Зробіть чіткіше фото рахунку."
        )

    # Resize while preserving aspect ratio.
    if max(width, height) > IMAGE_MAX_SIDE:
        image.thumbnail(
            (IMAGE_MAX_SIDE, IMAGE_MAX_SIDE),
            Image.Resampling.LANCZOS
        )

    output = BytesIO()

    # PNG preserves small text and digits without JPEG artifacts.
    image.save(
        output,
        format="PNG",
        optimize=True
    )

    prepared_data = output.getvalue()

    sent = {
        "width": image.width,
        "height": image.height,
        "bytes": len(prepared_data)
    }

    return PreparedImage(
        data=prepared_data,
        mime="image/png",
        original=original,
        sent=sent
    )

