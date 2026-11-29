"""Веб-рівень застосунку: сторінка розбору рахунків і JSON-ендпоінти.

Цей файл не знає ані як готується зображення, ані якою моделлю й за
якою інструкцією вилучено поля, ані якими правилами їх перевірено — усе
це в `app/images.py`, `app/llm.py`, `app/schema.py`, `app/rules.py` і
поєднується в `app/extraction.py`. Тут вирішується інше: що застосунок
приймає від сторінки, що віддає їй і з яким HTTP-статусом.

Запуск із папки pr7:

    uvicorn app.main:app --reload

Далі відкрийте http://127.0.0.1:8000
"""


from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.extraction import process
from app.images import ImageError, UPLOAD_MAX_BYTES
from app.llm import LLMError


BASE_DIR = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"
SAMPLES_DIR = BASE_DIR / "samples"


app = FastAPI(
    title="Сузір'я — перевірка накладних",
    description="Розпізнавання та перевірка накладних за допомогою ШІ",
    version="1.0.0"
)


if SAMPLES_DIR.exists():
    app.mount(
        "/samples",
        StaticFiles(directory=str(SAMPLES_DIR)),
        name="samples"
    )


@app.get("/", response_class=HTMLResponse)
async def index():
    """Відкриває головну сторінку застосунку."""

    index_file = TEMPLATES_DIR / "index.html"

    if not index_file.exists():
        raise HTTPException(
            status_code=500,
            detail=f"Файл не знайдено: {index_file}"
        )

    return index_file.read_text(encoding="utf-8")


@app.get("/health")
async def health():
    """Перевіряє доступність застосунку."""

    return {
        "status": "ok",
        "service": "invoice-extraction"
    }


@app.get("/api/samples")
async def get_samples():
    """Повертає список тестових зображень."""

    if not SAMPLES_DIR.exists():
        return {"samples": []}

    allowed_extensions = {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp"
    }

    samples = []

    for file in sorted(SAMPLES_DIR.iterdir()):
        if file.is_file() and file.suffix.lower() in allowed_extensions:
            samples.append({
                "name": file.name,
                "url": f"/samples/{file.name}"
            })

    return {"samples": samples}


@app.post("/api/extract")
async def extract_invoice(image: UploadFile = File(...)):
    """Приймає зображення та повертає результат перевірки накладної."""

    allowed_extensions = {
        ".png",
        ".jpg",
        ".jpeg",
        ".webp"
    }

    extension = Path(image.filename or "").suffix.lower()

    try:
        if extension not in allowed_extensions:
            raise HTTPException(
                status_code=415,
                detail="Підтримуються лише файли PNG, JPG, JPEG та WEBP."
            )

        content = await image.read(UPLOAD_MAX_BYTES + 1)

        if not content:
            raise HTTPException(
                status_code=400,
                detail="Завантажений файл порожній."
            )

        if len(content) > UPLOAD_MAX_BYTES:
            raise HTTPException(
                status_code=413,
                detail="Розмір файлу перевищує допустимий ліміт."
            )

        result = process(content)

        return {
            "decision": result.decision,
            "reasons": result.reasons,
            "document": result.document,
            "issues": [
                {
                    "field": issue.field,
                    "rule": issue.rule,
                    "message": issue.message,
                    "severity": issue.severity
                }
                for issue in result.issues
            ],
            "image": result.image,
            "model": result.model,
            "elapsed": result.elapsed,
            "usage": result.usage
        }

    except HTTPException:
        raise

    except ImageError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        )

    except LLMError as error:
        raise HTTPException(
            status_code=502,
            detail=f"Помилка під час звернення до моделі ШІ: {error}"
        )

    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=f"Не вдалося обробити відповідь моделі: {error}"
        )

    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Внутрішня помилка під час обробки документа."
        )

    finally:
        await image.close()