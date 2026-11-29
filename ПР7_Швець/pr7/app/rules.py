"""Програмні правила: перевірка змісту вилучених даних.

Схема (`app/schema.py`) каже, що IBAN — рядок, а сума — число. Чи це
справжній IBAN і чи сходиться сума з позиціями, схема не знає. Це знає
документ: у рахунку багато надлишковості — контрольні розряди в кодах,
підсумки, що мають дорівнювати сумі рядків, ПДВ, що має дорівнювати
п'ятій частині. Модель, яка прочитала 8 замість 3, цю надлишковість
порушує, і код це бачить. Правила тут не знають ні про модель, ні про
веб-рівень: на вході — перевірений за схемою словник, на виході — перелік
знайдених проблем.

Набір правил задано (розділ 2 практичної роботи):

* IBAN: формат і контрольне число за ISO 13616 (залишок mod 97);
* код постачальника й покупця: 8 цифр ЄДРПОУ з контрольним розрядом
  або 10 цифр РНОКПП;
* арифметика: кількість × ціна = сума в кожному рядку; сума рядків =
  разом без ПДВ; ПДВ = 20 % (або нуль для неплатника); разом + ПДВ =
  до сплати — з допуском на округлення, який ви оберете й обґрунтуєте;
* дати: існують, не з майбутнього, строк дії не раніше дати рахунку;
* покупець — ваша компанія (`reference/company.json`);
* постачальник відомий, і IBAN збігається з довідником
  (`reference/suppliers.json`);
* обовʼязкові поля присутні.

Рішення — ваші: які правила дають помилку, а які — попередження; чи
перевіряти правило, якщо потрібного поля немає; як рахувати гроші, щоб
0,1 + 0,2 не дало 0,30000000000000004.
"""


import json
import re

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path


REFERENCE_DIR = Path(__file__).resolve().parent.parent / "reference"

MONEY_TOLERANCE = Decimal("0.01")


@dataclass
class Issue:
    field: str
    rule: str
    message: str
    severity: str = "error"


def load_reference() -> tuple[dict, list[dict]]:
    """Load company and supplier reference data."""

    company_path = REFERENCE_DIR / "company.json"
    suppliers_path = REFERENCE_DIR / "suppliers.json"

    if not company_path.exists():
        raise FileNotFoundError(
            "Не знайдено reference/company.json."
        )

    if not suppliers_path.exists():
        raise FileNotFoundError(
            "Не знайдено reference/suppliers.json."
        )

    company = json.loads(
        company_path.read_text(encoding="utf-8")
    )

    suppliers = json.loads(
        suppliers_path.read_text(encoding="utf-8")
    )

    if not isinstance(suppliers, list):
        raise ValueError(
            "Довідник постачальників повинен бути списком."
        )

    return company, suppliers


def clean_text(value: object) -> str:
    """Normalize spaces and apostrophes."""

    if value is None:
        return ""

    text = str(value)

    text = text.replace("ʼ", "'")
    text = text.replace("’", "'")
    text = text.replace("`", "'")

    text = re.sub(r"\s+", " ", text)

    return text.strip().casefold()


def compact(value: object) -> str:
    """Remove spaces from codes and account numbers."""

    if value is None:
        return ""

    return re.sub(r"\s+", "", str(value))


def decimal_value(value: object) -> Decimal:
    """Convert a value to Decimal."""

    if value is None:
        raise InvalidOperation

    normalized = compact(value).replace(",", ".")

    number = Decimal(normalized)

    if not number.is_finite():
        raise InvalidOperation

    return number


def valid_iban(value: object) -> bool:
    """Validate Ukrainian IBAN using ISO 13616."""

    iban = compact(value).upper()

    if not re.fullmatch(r"UA[0-9]{27}", iban):
        return False

    rearranged = iban[4:] + iban[:4]

    remainder = 0

    for character in rearranged:
        if character.isalpha():
            expanded = str(
                ord(character) - ord("A") + 10
            )
        else:
            expanded = character

        for digit in expanded:
            remainder = (
                remainder * 10 + int(digit)
            ) % 97

    return remainder == 1


def valid_edrpou(value: object) -> bool:
    """Validate the eight-digit EDRPOU code."""

    code = compact(value)

    if not re.fullmatch(r"[0-9]{8}", code):
        return False

    weights = [1, 2, 3, 4, 5, 6, 7]

    if code[0] in "345":
        weights = [7, 1, 2, 3, 4, 5, 6]

    total = sum(
        weight * int(digit)
        for weight, digit in zip(weights, code[:7])
    )

    check_digit = total % 11

    if check_digit == 10:
        total = sum(
            (weight + 2) * int(digit)
            for weight, digit in zip(weights, code[:7])
        )

        check_digit = total % 11 % 10

    return int(code[-1]) == check_digit


def valid_rnokpp(value: object) -> bool:
    """Validate the ten-digit Ukrainian tax number."""

    code = compact(value)

    if not re.fullmatch(r"[0-9]{10}", code):
        return False

    weights = [-1, 5, 7, 9, 4, 6, 10, 5, 7]

    total = sum(
        weight * int(digit)
        for weight, digit in zip(weights, code[:9])
    )

    check_digit = abs(total) % 11 % 10

    return int(code[-1]) == check_digit


def valid_tax_code(value: object) -> bool:
    """Check EDRPOU or RNOKPP."""

    code = compact(value)

    if len(code) == 8:
        return valid_edrpou(code)

    if len(code) == 10:
        return valid_rnokpp(code)

    return False


def get_value(data: dict, *names, default=None):
    """Read a value using alternative dictionary keys."""

    for name in names:
        if name in data:
            return data[name]

    return default


def add_issue(
    issues: list[Issue],
    field: str,
    rule: str,
    message: str,
    severity: str = "error"
):
    issues.append(
        Issue(
            field=field,
            rule=rule,
            message=message,
            severity=severity
        )
    )


def check(document: dict) -> list[Issue]:
    """Check extracted invoice data."""

    issues = []

    if not isinstance(document, dict):
        add_issue(
            issues,
            "document",
            "structure",
            "Дані документа мають неправильну структуру."
        )
        return issues

    company, suppliers = load_reference()

    if document.get("document_type") != "invoice":
        add_issue(
            issues,
            "document_type",
            "document_type",
            "Документ не є рахунком на оплату."
        )
        return issues

    # Required top-level fields.
    required_fields = [
        "invoice_number",
        "date",
        "supplier",
        "buyer",
        "items",
        "total_without_vat",
        "vat",
        "total_due"
    ]

    for field in required_fields:
        value = document.get(field)

        if value is None or value == "":
            add_issue(
                issues,
                field,
                "required",
                "Обов'язкове поле відсутнє або не прочитане."
            )

    # Date validation.
    invoice_date = None
    date_value = document.get("date")

    if date_value:
        try:
            invoice_date = date.fromisoformat(date_value)

            if invoice_date > date.today():
                add_issue(
                    issues,
                    "date",
                    "future_date",
                    "Дата рахунку знаходиться в майбутньому."
                )

        except (ValueError, TypeError):
            add_issue(
                issues,
                "date",
                "date_format",
                "Дата рахунку має неправильний формат."
            )

    valid_until = document.get("valid_until")

    if valid_until:
        try:
            expiration_date = date.fromisoformat(valid_until)

            if expiration_date > date.today():
                pass

            if invoice_date and expiration_date < invoice_date:
                add_issue(
                    issues,
                    "valid_until",
                    "date_order",
                    "Строк дії раніше дати рахунку."
                )

        except (ValueError, TypeError):
            add_issue(
                issues,
                "valid_until",
                "date_format",
                "Неправильний формат строку дії."
            )

    # Buyer validation.
    buyer = document.get("buyer")

    if not isinstance(buyer, dict):
        buyer = {}

    company_name = get_value(
        company,
        "name",
        "company_name",
        default=""
    )

    company_code = get_value(
        company,
        "code",
        "edrpou",
        "tax_id",
        default=""
    )

    buyer_name = buyer.get("name")
    buyer_code = buyer.get("code")

    if buyer_code:
        if not valid_tax_code(buyer_code):
            add_issue(
                issues,
                "buyer.code",
                "tax_code",
                "Код покупця має неправильний формат або контрольний розряд."
            )

    if buyer_name and clean_text(buyer_name) != clean_text(company_name):
        add_issue(
            issues,
            "buyer.name",
            "buyer_name",
            "Покупцем у рахунку вказана інша компанія."
        )

    if buyer_code and compact(buyer_code) != compact(company_code):
        add_issue(
            issues,
            "buyer.code",
            "buyer_code",
            "Код покупця не збігається з реквізитами нашої компанії."
        )

    # Supplier validation.
    supplier = document.get("supplier")

    if not isinstance(supplier, dict):
        supplier = {}

    supplier_name = supplier.get("name")
    supplier_code = supplier.get("code")
    supplier_iban = supplier.get("iban")

    if supplier_code and not valid_tax_code(supplier_code):
        add_issue(
            issues,
            "supplier.code",
            "tax_code",
            "Код постачальника має неправильний формат або контрольний розряд."
        )

    if supplier_iban and not valid_iban(supplier_iban):
        add_issue(
            issues,
            "supplier.iban",
            "iban_checksum",
            "IBAN має неправильний формат або контрольне число."
        )

    found_supplier = None

    for item in suppliers:
        reference_name = get_value(item, "name", default="")
        reference_code = get_value(
            item,
            "code",
            "edrpou",
            "tax_id",
            default=""
        )

        name_matches = (
            supplier_name
            and clean_text(supplier_name) == clean_text(reference_name)
        )

        code_matches = (
            supplier_code
            and compact(supplier_code) == compact(reference_code)
        )

        if name_matches or code_matches:
            found_supplier = item
            break

    if found_supplier is None:
        add_issue(
            issues,
            "supplier",
            "supplier_unknown",
            "Постачальника не знайдено у довіднику."
        )

    else:
        reference_code = get_value(
            found_supplier,
            "code",
            "edrpou",
            "tax_id",
            default=""
        )

        reference_iban = get_value(
            found_supplier,
            "iban",
            default=""
        )

        if supplier_code and compact(supplier_code) != compact(reference_code):
            add_issue(
                issues,
                "supplier.code",
                "supplier_code_mismatch",
                "Код постачальника не збігається з довідником."
            )

        if supplier_iban and compact(supplier_iban).upper() != compact(reference_iban).upper():
            add_issue(
                issues,
                "supplier.iban",
                "supplier_iban_mismatch",
                "IBAN не збігається з довідником постачальників."
            )

    # Items and arithmetic.
    items = document.get("items")

    if not isinstance(items, list):
        items = []

    total_items = Decimal("0")
    all_items_valid = True

    for number, item in enumerate(items):
        if not isinstance(item, dict):
            all_items_valid = False

            add_issue(
                issues,
                f"items.{number}",
                "item_structure",
                "Неправильна структура позиції."
            )
            continue

        for field in ("name", "unit", "quantity", "price", "amount"):
            if item.get(field) is None or item.get(field) == "":
                all_items_valid = False

                add_issue(
                    issues,
                    f"items.{number}.{field}",
                    "required",
                    "Значення позиції відсутнє або не прочитане."
                )

        try:
            quantity = decimal_value(item.get("quantity"))
            price = decimal_value(item.get("price"))
            amount = decimal_value(item.get("amount"))

            calculated_amount = (
                quantity * price
            ).quantize(Decimal("0.01"))

            amount = amount.quantize(Decimal("0.01"))

            if abs(calculated_amount - amount) > MONEY_TOLERANCE:
                add_issue(
                    issues,
                    f"items.{number}.amount",
                    "line_arithmetic",
                    "Кількість × ціна не дорівнює сумі позиції."
                )

            total_items += amount

        except (InvalidOperation, TypeError, ValueError):
            all_items_valid = False

    # Totals.
    total_without_vat = None
    vat = None
    total_due = None

    try:
        if document.get("total_without_vat") is not None:
            total_without_vat = decimal_value(
                document["total_without_vat"]
            )
    except (InvalidOperation, TypeError, ValueError):
        add_issue(
            issues,
            "total_without_vat",
            "number",
            "Сума без ПДВ має неправильний формат."
        )

    try:
        if document.get("vat") is not None:
            vat = decimal_value(document["vat"])
    except (InvalidOperation, TypeError, ValueError):
        add_issue(
            issues,
            "vat",
            "number",
            "Сума ПДВ має неправильний формат."
        )

    try:
        if document.get("total_due") is not None:
            total_due = decimal_value(document["total_due"])
    except (InvalidOperation, TypeError, ValueError):
        add_issue(
            issues,
            "total_due",
            "number",
            "Сума до сплати має неправильний формат."
        )

    if (
        all_items_valid
        and items
        and total_without_vat is not None
    ):
        total_items = total_items.quantize(Decimal("0.01"))
        total_without_vat = total_without_vat.quantize(Decimal("0.01"))

        if abs(total_items - total_without_vat) > MONEY_TOLERANCE:
            add_issue(
                issues,
                "total_without_vat",
                "items_total",
                "Сума позицій не дорівнює сумі без ПДВ."
            )

    # VAT depends on the supplier reference.
    if (
        found_supplier is not None
        and total_without_vat is not None
        and vat is not None
    ):
        vat_payer = bool(
            get_value(
                found_supplier,
                "vat_payer",
                "is_vat_payer",
                default=False
            )
        )

        if vat_payer:
            expected_vat = (
                total_without_vat * Decimal("0.20")
            ).quantize(Decimal("0.01"))
        else:
            expected_vat = Decimal("0.00")

        vat = vat.quantize(Decimal("0.01"))

        if abs(vat - expected_vat) > MONEY_TOLERANCE:
            add_issue(
                issues,
                "vat",
                "vat_calculation",
                "Сума ПДВ не відповідає статусу платника ПДВ."
            )

    # Final amount.
    if (
        total_without_vat is not None
        and vat is not None
        and total_due is not None
    ):
        expected_total = (
            total_without_vat + vat
        ).quantize(Decimal("0.01"))

        total_due = total_due.quantize(Decimal("0.01"))

        if abs(total_due - expected_total) > MONEY_TOLERANCE:
            add_issue(
                issues,
                "total_due",
                "total_arithmetic",
                "Сума без ПДВ плюс ПДВ не дорівнює сумі до сплати."
            )

    return issues

