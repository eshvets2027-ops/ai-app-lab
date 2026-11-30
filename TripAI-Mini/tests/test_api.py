from fastapi.testclient import TestClient

from app.main import app
from app.routes.trips import get_trip_generator
from app.schemas import Activity, TripDay, TripDraft

client = TestClient(app)


def make_draft(request, previous_names, economy_mode) -> TripDraft:
    day_list = []
    for day_number in range(1, request.days + 1):
        day_list.append(
            TripDay(
                day_number=day_number,
                title=f"День {day_number}",
                morning=[
                    Activity(
                        name=f"Місце {day_number}",
                        description="Короткий опис місця.",
                        time_estimate="Близько 1 години",
                        estimated_cost=5,
                    )
                ],
                afternoon=[
                    Activity(
                        name=f"Прогулянка {day_number}",
                        description="Прогулянка містом.",
                        time_estimate="Близько 2 годин",
                        estimated_cost=0,
                    )
                ],
                evening=[
                    Activity(
                        name=f"Вечір {day_number}",
                        description="Вільний вечір.",
                        time_estimate="За бажанням",
                        estimated_cost=4,
                    )
                ],
                accommodation_estimate=20,
                meals_estimate=12,
                transport_estimate=4,
                other_estimate=2,
                food_tip="Спробуйте місцеві страви.",
                transport_tip="Пересувайтеся громадським транспортом.",
            )
        )
    return TripDraft(
        destination=request.destination,
        summary="Маршрут з приблизною оцінкою витрат.",
        days=day_list,
    )


def test_health_endpoint() -> None:
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_generate_validates_trip_parameters_before_calling_generator() -> None:
    response = client.post(
        "/api/trips/generate",
        json={"destination": "Прага", "budget": 50, "currency": "EUR", "days": 15},
    )

    assert response.status_code == 422


def test_generate_returns_exact_day_count_and_server_computed_budget() -> None:
    app.dependency_overrides[get_trip_generator] = lambda: make_draft
    try:
        response = client.post(
            "/api/trips/generate",
            json={"destination": "Прага", "budget": 200, "currency": "EUR", "days": 2},
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    result = response.json()
    assert len(result["days"]) == 2
    assert result["budget"]["estimatedTotal"] == 94
    assert result["budget"]["withinBudget"] is True
    assert result["budget"]["currency"] == "EUR"


def test_regenerate_keeps_request_parameters_and_uses_alternative_mode() -> None:
    seen: dict[str, object] = {}

    def alternate(request, previous_names, economy_mode) -> TripDraft:
        seen["destination"] = request.destination
        seen["budget"] = request.budget
        seen["days"] = request.days
        seen["previous"] = previous_names
        seen["economy"] = economy_mode
        return make_draft(request, previous_names, economy_mode)

    app.dependency_overrides[get_trip_generator] = lambda: alternate
    try:
        response = client.post(
            "/api/trips/regenerate",
            json={
                "destination": "Львів",
                "budget": 300,
                "currency": "UAH",
                "days": 1,
                "previousActivityNames": ["Оперний театр"],
                "economyMode": True,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert response.status_code == 200
    assert seen == {
        "destination": "Львів",
        "budget": 300,
        "days": 1,
        "previous": ["Оперний театр"],
        "economy": True,
    }
