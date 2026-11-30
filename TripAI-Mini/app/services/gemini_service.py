
from __future__ import annotations

import json
import logging
import time
from functools import lru_cache
from typing import Any

from google import genai
from google.genai import errors, types
from pydantic import ValidationError

from app.config import settings
from app.schemas import (
    TripDraft,
    TripInput,
    normalize_activity_name,
)

logger = logging.getLogger(__name__)

MAX_API_ATTEMPTS = 2
MAX_FORMAT_ATTEMPTS = 2


def _gemini_response_schema() -> dict[str, Any]:
    schema = TripDraft.model_json_schema(by_alias=True)
    definitions = schema.get("$defs", {})

    allowed_fields = {
        "type",
        "properties",
        "required",
        "items",
        "enum",
        "description",
        "format",
        "nullable",
        "propertyOrdering",
    }

    def clean_schema(node: dict[str, Any]) -> dict[str, Any]:
        if "$ref" in node:
            ref_name = node["$ref"].split("/")[-1]
            return clean_schema(definitions[ref_name])

        result = {}

        for key, value in node.items():
            if key not in allowed_fields:
                continue

            if key == "properties":
                result[key] = {
                    name: clean_schema(property_schema)
                    for name, property_schema in value.items()
                }
            elif key == "items":
                result[key] = clean_schema(value)
            else:
                result[key] = value

        return result

    return clean_schema(schema)


SYSTEM_INSTRUCTION = """Ти — уважний туристичний планувальник TripAI Mini.

Відповідай українською мовою та повертай лише дані,
що відповідають наданій JSON-схемі.

Створюй логічний маршрут на кожен запитаний день:
ранок, день і вечір, різноманітні туристичні місця,
короткі описи, приблизна тривалість, поради щодо їжі
та пересування.

Використовуй реальні міста, відомі туристичні об'єкти
та місця, які можна обґрунтовано ідентифікувати.
Не вигадуй назви міст, пам'яток, закладів чи музеїв.
Якщо напрямок невідомий або не можеш його ідентифікувати,
не вигадуй для нього маршрут.

Усі ціни є приблизними оцінками на одну людину
у валюті запиту. Не вигадуй підтверджені ціни,
години роботи, адреси, розклади чи доступність.

ВАЖЛИВО:
- Не занижуй ціни штучно заради відповідності бюджету.
- Не перетворюй вартість у гривнях на іншу валюту.
- Враховуй реальні витрати для конкретної країни та міста.
- Якщо бюджет недостатній, не намагайся будь-якою
  ціною вкластися в нього.
- Показуй реалістичні оцінки, навіть якщо вони
  перевищують бюджет.
- Не вигадуй безкоштовний вхід до платних об'єктів.
- Не включай авіаквитки та страхування.
- Не дублюй вартість активностей у витратах на харчування,
  проживання, транспорт та інші категорії.
- Усі суми мають бути невід'ємними.

В економному режимі віддавай перевагу безкоштовним
місцям, пішим прогулянкам, громадському транспорту
та недорогій їжі, але не вигадуй нереалістичні ціни.

Не повторюй назви активностей із попереднього маршруту.

Валюта запиту є обов'язковою.
Використовуй виключно її для всіх грошових значень.
Якщо валюта UAH — усі суми в гривнях.
Якщо валюта EUR — усі суми в євро.
Якщо валюта USD — усі суми в доларах США.
Не змінюй валюту та не конвертуй її самостійно.

ФІНАНСОВА РЕАЛІСТИЧНІСТЬ ПОДОРОЖІ:

1. Ніколи не підлаштовуй реальні ціни під бюджет користувача.
2. Не вигадуй дешеві квитки, їжу, транспорт або проживання.
3. Якщо бюджету недостатньо для подорожі,
   прямо повідом про це через поле summary.
4. Якщо бюджет дозволяє лише одноденну поїздку,
   не плануй ночівлі.
5. Якщо проживання не передбачене бюджетом,
   не додавай багатоденну подорож із ночівлями.
6. Якщо користувач повідомив, що дорога вже оплачена,
   не враховуй її повторно.
7. Якщо користувач має їжу із собою,
   не додавай її вартість до витрат.
8. Для дуже обмеженого бюджету пропонуй безкоштовні
   локації та піші прогулянки.
9. Навіть безкоштовний маршрут повинен враховувати
   необхідність води, харчування та безпечного повернення.
10. Якщо подорож за вказаних умов неможлива,
    не вигадуй маршрут заради заповнення всіх днів.
11. Усі суми повинні відповідати вибраній валюті.
12. Враховуй реальну вартість життя в конкретному місті
    та країні.

ПЕРЕВІРКА НАЗВИ МІСТА:

1. Перед створенням маршруту визнач, чи є введена назва
   реальним географічним населеним пунктом.
2. Не вигадуй міста, країни, райони або туристичні локації.
3. Якщо назва міста не існує або її неможливо розпізнати,
   не створюй маршрут.
4. У такому випадку в полі summary напиши:
   "Не вдалося розпізнати місто. Можливо, у назві є помилка.
   Перевірте правильність написання."
5. Якщо назва містить очевидну друкарську помилку,
   запропонуй правильний варіант, але не виправляй його
   без підтвердження користувача.
6. Не сприймай випадковий набір літер як назву міста.
7. Використовуй лише реальні населені пункти.
"""


class GeminiServiceError(Exception):
    """Base error for failures while generating a route."""


class GeminiNotConfiguredError(GeminiServiceError):
    """The server has no Gemini API key configured."""


class GeminiRateLimitError(GeminiServiceError):
    """Gemini rejected the request because of a rate limit."""


class GeminiTimeoutError(GeminiServiceError):
    """Gemini did not respond before the configured timeout."""


class GeminiUnavailableError(GeminiServiceError):
    """Gemini is temporarily unavailable."""


class GeminiOutputError(GeminiServiceError):
    """The model did not return a usable itinerary."""


@lru_cache(maxsize=1)
def _client() -> genai.Client:
    if not settings.gemini_api_key:
        raise GeminiNotConfiguredError(
            "Додайте GEMINI_API_KEY у Replit Secrets або "
            "до локального .env файлу."
        )

    return genai.Client(
        api_key=settings.gemini_api_key,
        vertexai=False,
        http_options=types.HttpOptions(
            timeout=settings.gemini_timeout_seconds * 1000
        ),
    )


def _status_code(error: Exception) -> int | None:
    code = (
        getattr(error, "code", None)
        or getattr(error, "status_code", None)
    )

    if code is None:
        code = getattr(
            getattr(error, "response", None),
            "status_code",
            None,
        )

    try:
        return int(code) if code is not None else None
    except (TypeError, ValueError):
        return None


def _is_timeout(error: Exception) -> bool:
    class_name = type(error).__name__.casefold()
    return "timeout" in class_name or "deadline" in class_name


def _is_transient(error: Exception) -> bool:
    code = _status_code(error)

    return (
        code == 429
        or code in (408, 425)
        or (code is not None and code >= 500)
        or _is_timeout(error)
    )


def _call_gemini(prompt: str) -> Any:
    client = _client()
    last_error: Exception | None = None

    for attempt in range(MAX_API_ATTEMPTS):
        try:
            return client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    response_mime_type="application/json",
                    response_schema=_gemini_response_schema(),
                    max_output_tokens=8192,
                    temperature=0.8,
                ),
            )

        except Exception as error:
            last_error = error

            if (
                not _is_transient(error)
                or attempt + 1 >= MAX_API_ATTEMPTS
            ):
                break

            time.sleep(0.5 * (attempt + 1))

    assert last_error is not None

    status = _status_code(last_error)

    logger.error(
        "Gemini API request failed: status=%s, type=%s, details=%s",
        status,
        type(last_error).__name__,
        str(last_error),
    )

    if status == 429:
        raise GeminiRateLimitError from last_error

    if _is_timeout(last_error):
        raise GeminiTimeoutError from last_error

    if status is not None and status >= 500:
        raise GeminiUnavailableError from last_error

    if isinstance(last_error, errors.APIError):
        raise GeminiServiceError from last_error

    if _is_transient(last_error):
        raise GeminiUnavailableError from last_error

    raise GeminiServiceError from last_error


def _parse_draft(response: Any) -> TripDraft:
    parsed = getattr(response, "parsed", None)

    if parsed is not None:
        try:
            if isinstance(parsed, TripDraft):
                return parsed

            return TripDraft.model_validate(parsed)

        except ValidationError as error:
            raise GeminiOutputError(
                "Gemini повернув маршрут у неправильному форматі."
            ) from error

    response_text = getattr(response, "text", None)

    if not response_text:
        raise GeminiOutputError(
            "Gemini повернув порожню відповідь."
        )

    try:
        return TripDraft.model_validate(
            json.loads(response_text)
        )

    except (json.JSONDecodeError, ValidationError, TypeError) as error:
        raise GeminiOutputError(
            "Gemini повернув маршрут у неправильному форматі."
        ) from error


def _prompt(
    trip: TripInput,
    previous_activity_names: list[str],
    economy_mode: bool,
    correction: str | None = None,
) -> str:

    if economy_mode:
        budget_mode = (
            "Склади економний маршрут, але зберігай "
            "реалістичність цін. Не підлаштовуй ціни "
            "під бюджет користувача."
        )
    else:
        budget_mode = (
            "Склади маршрут із реалістичними витратами. "
            "Не підганяй їх під бюджет. Якщо бюджет "
            "недостатній, орієнтовні витрати можуть "
            "його перевищувати."
        )

    payload = {
        "місто": trip.destination,
        "загальний_бюджет": trip.budget,
        "валюта": trip.currency,
        "обов'язкова_валюта_для_всіх_сум": trip.currency,
        "кількість_днів": trip.days,
        "попередні_назви_активностей_для_уникнення": (
            previous_activity_names
        ),
        "економний_режим": economy_mode,
    }

    extra = ""

    if correction:
        extra = (
            "\nВиправлення попередньої відповіді: "
            f"{correction}"
        )

    return (
        "Сплануй індивідуальну подорож за параметрами нижче. "
        "Для кожного дня заповни окремі списки morning, "
        "afternoon та evening, поради з харчування "
        "і пересування, а також окремі приблизні оцінки "
        "проживання, харчування, місцевого транспорту "
        "та інших витрат. "
        f"{budget_mode} "
        "Не додавай до оцінок квитки до міста.\n"
        f"Параметри: {json.dumps(payload, ensure_ascii=False)}"
        f"{extra}"
    )



def _validate_route(
    draft: TripDraft,
    trip: TripInput,
    previous_activity_names: list[str],
    economy_mode: bool,
) -> TripDraft:

    # An empty itinerary means that the model could not create a route.
    if not draft.days:
        if draft.summary.strip():
            return draft

        raise GeminiOutputError(
            "Gemini не зміг створити маршрут."
        )

    if len(draft.days) != trip.days:
        raise GeminiOutputError(
            f"Очікувалося {trip.days} днів, "
            f"отримано {len(draft.days)}."
        )

    expected_numbers = list(range(1, trip.days + 1))
    actual_numbers = [
        day.day_number for day in draft.days
    ]

    if actual_numbers != expected_numbers:
        raise GeminiOutputError(
            "Номери днів у маршруті не відповідають запиту."
        )

    previous = {
        normalize_activity_name(name)
        for name in previous_activity_names
        if normalize_activity_name(name)
    }

    current = {
        normalize_activity_name(activity.name)
        for day in draft.days
        for period in (
            day.morning,
            day.afternoon,
            day.evening,
        )
        for activity in period
    }

    if (
        previous
        and current
        and len(previous & current) > max(1, len(current) // 2)
    ):
        raise GeminiOutputError(
            "Новий маршрут повторює забагато "
            "попередніх активностей."
        )

    return draft



def generate_itinerary(
    trip: TripInput,
    previous_activity_names: list[str] | None = None,
    economy_mode: bool = False,
) -> TripDraft:

    previous = previous_activity_names or []
    correction: str | None = None
    last_error: GeminiOutputError | None = None

    for format_attempt in range(MAX_FORMAT_ATTEMPTS):
        response = _call_gemini(
            _prompt(
                trip,
                previous,
                economy_mode,
                correction,
            )
        )

        try:
            draft = _parse_draft(response)

            return _validate_route(
                draft,
                trip,
                previous,
                economy_mode,
            )

        except GeminiOutputError as error:
            last_error = error

            correction = (
                f"{error} Поверни рівно {trip.days} днів "
                "з послідовною нумерацією; для альтернативи "
                "не повторюй попередні активності."
            )

            if format_attempt + 1 >= MAX_FORMAT_ATTEMPTS:
                break

    raise last_error or GeminiOutputError(
        "Не вдалося перевірити маршрут."
    )
