"""Конвеєр обробки документа: від байтів файлу до рішення, що з ним робити.

Єдине місце, яке знає всі кроки послідовно: підготувати зображення
(`images.prepare`), вилучити поля (`llm.extract`), перевірити їх
правилами (`rules.check`) і вирішити долю документа. Учасники одне про
одного не знають: модуль зображень — про модель, модель — про правила,
правила — про веб-рівень.

Рішення про документ — одне з трьох:

* `auto` — дані можна передати в реєстр платежів без людини;
* `review` — дані є, але їх має переглянути людина: причини перелічено;
* `reject` — це не рахунок на оплату або з документа нічого не взяти.

Рішення ухвалює код за результатами перевірок, а не модель. Функції
нижче — заготовки:

* які перевірки мають бути пройдені для `auto` і чи всі проблеми
  однаково важкі: неправильна одиниця виміру і неправильний IBAN
  коштують по-різному;
* що робити з полем, якого модель не прочитала, і з полем, яке вона
  прочитала, але про яке сама сказала, що не впевнена;
* що вимірювати окремо: підготовку, вилучення, перевірки.
"""


from dataclasses import dataclass, field
from time import perf_counter

from app.images import prepare
from app.llm import extract
from app.rules import check


@dataclass
class Result:
    decision: str
    reasons: list
    document: dict | None
    issues: list = field(default_factory=list)
    image: dict = field(default_factory=dict)
    model: str | None = None
    elapsed: dict = field(default_factory=dict)
    usage: dict = field(default_factory=dict)


def decide(document, issues):
    """Визначає остаточне рішення щодо накладної."""

    reasons = []

    if not document:
        return "reject", ["Не вдалося отримати дані документа."]

    if document.get("document_type") != "invoice":
        return "reject", ["Зображення не містить рахунок-фактуру або накладну."]

    supplier = document.get("supplier") or {}
    buyer = document.get("buyer") or {}
    items = document.get("items") or {}
    totals = document.get("totals") or {}

    if not supplier.get("name") and not buyer.get("name") and not items:
        return "reject", ["Не вдалося розпізнати основні дані документа."]

    for issue in issues:
        reasons.append(issue.message)

    if issues:
        return "review", reasons

    required_values = [
        document.get("invoice_number"),
        document.get("date"),
        supplier.get("name"),
        supplier.get("code"),
        supplier.get("iban"),
        buyer.get("name"),
        buyer.get("code"),
        totals.get("total")
    ]

    if not all(value is not None and value != "" for value in required_values):
        return "review", ["Не всі обов'язкові поля документа заповнені."]

    if not items:
        return "review", ["У документі не знайдено товарних позицій."]

    return "auto", ["Документ пройшов усі перевірки."]


def process(content: bytes) -> Result:
    """Виконує повний цикл обробки зображення накладної."""

    elapsed = {}

    try:
        start = perf_counter()
        prepared = prepare(content)
        elapsed["image"] = round(perf_counter() - start, 3)

        start = perf_counter()
        llm_result = extract(prepared)
        elapsed["model"] = round(perf_counter() - start, 3)

        document = llm_result.get("document")

        start = perf_counter()
        issues = check(document)
        elapsed["validation"] = round(perf_counter() - start, 3)

        decision, reasons = decide(document, issues)

        return Result(
            decision=decision,
            reasons=reasons,
            document=document,
            issues=issues,
            image={
                "original": prepared.original,
                "sent": prepared.sent
            },
            model=llm_result.get("model"),
            elapsed=elapsed,
            usage=llm_result.get("usage", {})
        )

    except Exception:
        raise
