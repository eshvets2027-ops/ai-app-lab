
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

from fastapi import APIRouter, Depends, HTTPException

from app.schemas import (
    TripDraft,
    TripInput,
    TripPlan,
    TripVariationInput,
)
from app.services.budget_service import calculate_budget
from app.services.gemini_service import (
    GeminiNotConfiguredError,
    GeminiOutputError,
    GeminiRateLimitError,
    GeminiServiceError,
    GeminiTimeoutError,
    GeminiUnavailableError,
    generate_itinerary,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/trips", tags=["trips"])

TripGenerator = Callable[
    [TripInput, list[str] | None, bool],
    TripDraft,
]


def get_trip_generator() -> TripGenerator:
    return generate_itinerary


def _as_plan(trip: TripInput, draft: TripDraft) -> TripPlan:
    return TripPlan(
        destination=draft.destination,
        summary=draft.summary,
        days=draft.days,
        budget=calculate_budget(trip, draft.days),
        disclaimer=(
            "Усі ціни й тривалості орієнтовні. "
            "Перевірте графік роботи та вартість перед поїздкою. "
            "Авіаквитки, страхування та бронювання не включені."
        ),
    )


async def _generate(
    trip: TripInput,
    previous_names: list[str] | None,
    economy_mode: bool,
    generator: TripGenerator,
) -> TripPlan:
    try:
        draft = await asyncio.to_thread(
            generator,
            trip,
            previous_names,
            economy_mode,
        )
        if not draft.days:
            raise HTTPException(
                status_code=422,
                detail=draft.summary,
            )

        return _as_plan(trip, draft)

    except GeminiNotConfiguredError as error:
        logger.exception("Gemini API key is not configured")
        raise HTTPException(
            status_code=503,
            detail=str(error),
        ) from error

    except GeminiRateLimitError as error:
        logger.exception("Gemini rate limit error")
        raise HTTPException(
            status_code=429,
            detail=(
                "Gemini тимчасово обмежив запити. "
                "Спробуйте ще раз трохи пізніше."
            ),
        ) from error

    except GeminiTimeoutError as error:
        logger.exception("Gemini request timeout")
        raise HTTPException(
            status_code=504,
            detail=(
                "Gemini не відповів вчасно. "
                "Спробуйте створити маршрут ще раз."
            ),
        ) from error

    except GeminiOutputError as error:
        logger.exception("Gemini returned invalid itinerary")
        raise HTTPException(
            status_code=502,
            detail=str(error),
        ) from error

    except (GeminiUnavailableError, GeminiServiceError) as error:
        logger.exception("Gemini service error")
        raise HTTPException(
            status_code=502,
            detail=str(error) or (
                "Сервіс генерації тимчасово недоступний."
            ),
        ) from error


    except GeminiOutputError as exc:
        logger.exception("Gemini returned invalid itinerary")
        raise HTTPException(
            status_code=502,
            detail="Не вдалося сформувати маршрут. Спробуйте ще раз.",
        ) from exc

    except (GeminiUnavailableError, GeminiServiceError) as exc:
        logger.exception("Gemini service error")
        raise HTTPException(
            status_code=502,
            detail="Сервіс генерації маршруту тимчасово недоступний.",
        ) from exc

    except HTTPException:
        raise

    except Exception as exc:
        logger.exception("Unexpected error while generating itinerary")
        raise HTTPException(
            status_code=500,
            detail="Виникла непередбачена помилка під час створення маршруту.",
        ) from exc
    except Exception as error:
        logger.exception(
            "Unexpected error while generating itinerary"
        )
        raise HTTPException(
            status_code=500,
            detail="Внутрішня помилка під час створення маршруту.",
        ) from error


@router.post("/generate", response_model=TripPlan)
async def generate_trip(
    request: TripInput,
    generator: TripGenerator = Depends(get_trip_generator),
) -> TripPlan:
    return await _generate(
        request,
        None,
        False,
        generator,
    )


@router.post("/regenerate", response_model=TripPlan)
async def regenerate_trip(
    request: TripVariationInput,
    generator: TripGenerator = Depends(get_trip_generator),
) -> TripPlan:
    return await _generate(
        request,
        request.previous_activity_names,
        request.economy_mode,
        generator,
    )
