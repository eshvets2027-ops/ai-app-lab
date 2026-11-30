from app.schemas import Activity, TripDay, TripInput
from app.services.budget_service import calculate_budget


def make_day() -> TripDay:
    return TripDay(
        day_number=1,
        title="Центр міста",
        morning=[
            Activity(
                name="Музей",
                description="Невеликий музей",
                time_estimate="Близько 2 годин",
                estimated_cost=12.5,
            )
        ],
        afternoon=[
            Activity(
                name="Піша прогулянка",
                description="Історичний центр",
                time_estimate="Близько 1 години",
                estimated_cost=0,
            )
        ],
        evening=[
            Activity(
                name="Вечеря",
                description="Місцева кухня",
                time_estimate="Близько 1 години",
                estimated_cost=0,
            )
        ],
        accommodation_estimate=45,
        meals_estimate=28,
        transport_estimate=7.25,
        other_estimate=3,
        food_tip="Оберіть заклад трохи далі від головної площі.",
        transport_tip="Для коротких поїздок розгляньте громадський транспорт.",
    )


def test_budget_calculates_categories_and_remaining_amount() -> None:
    trip = TripInput(destination="Прага", budget=150, currency="EUR", days=1)

    result = calculate_budget(trip, [make_day()])

    assert result.estimated_total == 95.75
    assert result.remaining == 54.25
    assert result.per_day == 95.75
    assert result.within_budget is True
    assert {category.key: category.amount for category in result.breakdown} == {
        "accommodation": 45,
        "meals": 28,
        "transport": 7.25,
        "activities": 12.5,
        "other": 3,
    }


def test_budget_flags_over_budget_and_uses_zero_share_for_empty_trip() -> None:
    trip = TripInput(destination="Прага", budget=50, currency="EUR", days=1)

    result = calculate_budget(trip, [make_day()])

    assert result.within_budget is False
    assert result.remaining == -45.75

    empty_trip = TripInput(destination="Київ", budget=50, currency="UAH", days=1)
    empty_result = calculate_budget(empty_trip, [])
    assert empty_result.estimated_total == 0
    assert all(category.share_percent == 0 for category in empty_result.breakdown)
