# TripAI Mini

TripAI Mini створює персональні маршрути подорожей українською мовою та рахує приблизні витрати на основі міста, бюджету й кількості днів.

## Можливості

- Маршрут на 1–14 днів із ранковими, денними та вечірніми активностями.
- Короткі описи, приблизна тривалість, приблизна вартість активностей, поради щодо їжі та місцевого транспорту.
- Розрахунок бюджету на сервері за категоріями: проживання, харчування, транспорт, розваги та інші витрати.
- Залишок, витрати за день і попередження, якщо сума перевищує бюджет.
- Повторна генерація іншого маршруту та окремий економний режим.
- Валідація запитів, обмежений повтор запиту до Gemini при тимчасовій помилці та зрозумілі повідомлення про проблеми.

Рекомендації й суми приблизні, не є підтвердженими фактами. Перевіряйте місця, графік роботи та ціни перед поїздкою. Авіаквитки, страхування й бронювання не включені. Історія подорожей не зберігається.

## Технології

- Python 3.13, FastAPI, Pydantic
- Google Gen AI SDK для Python
- React, Vite, TypeScript і CSS для вебінтерфейсу
- OpenAPI, Orval і Zod для узгодження API-контракту
- Pytest та HTTPX для тестів

SQLite не підключено: збереження історії було необов'язковим, а перша версія не потребує бази даних.

## Налаштування Gemini

1. Створіть Gemini API key у [Google AI Studio](https://aistudio.google.com/apikey).
2. У Replit додайте його як секрет з назвою `GEMINI_API_KEY`.
3. Для локального запуску скопіюйте `.env.example` у `.env` і додайте ключ у цей локальний файл:

```dotenv
GEMINI_API_KEY=ваш_ключ
GEMINI_MODEL=gemini-3.8-flash
GEMINI_TIMEOUT_SECONDS=40
```

Не додавайте справжній ключ до Git. `.env` ігнорується Git; у браузер ключ не передається. Назву моделі можна змінити змінною `GEMINI_MODEL`.

Якщо ключ не налаштовано, сервер повертає помилку конфігурації замість демонстраційного маршруту.

## Запуск у Replit

Встановіть `GEMINI_API_KEY` у Secrets і відкрийте Preview TripAI Mini.

## Локальне встановлення та запуск

Потрібні Python 3.13, Node.js 24 і pnpm.

```bash
pnpm install
python3.13 -m pip install -r requirements.txt
cp .env.example .env
```

Додайте Gemini key до `.env`, потім зберіть frontend і запустіть FastAPI:

```bash
PORT=5173 BASE_PATH=/ pnpm --filter @workspace/tripai-mini run build
python3.13 -m uvicorn app.main:app --reload --host 0.0.0.0 --port 8080
```

Відкрийте `http://localhost:8080`. FastAPI віддає зібраний інтерфейс і API з одного порту.

### Windows (PowerShell)

```powershell
corepack pnpm install
py -3.13 -m pip install -r requirements.txt
```

Запустіть проєкт зі скриптом:

```powershell
.\start.ps1
```

Під час першого запуску скрипт створить `.env` з шаблону, якщо файлу ще немає. Додайте до нього `GEMINI_API_KEY`, щоб увімкнути генерацію маршрутів. Відкрийте `http://localhost:8080`.

## API

- `GET /api/health` — перевірка сервера.
- `POST /api/trips/generate` — створення маршруту.
- `POST /api/trips/regenerate` — альтернативний або економний маршрут.

Приклад запиту:

```json
{
  "destination": "Прага",
  "budget": 600,
  "currency": "EUR",
  "days": 4
}
```

Запит на повторну генерацію має ті самі поля, а також `previousActivityNames` і `economyMode`. FastAPI автоматично документує API за адресою `/docs`.

## Тести

Тести перевіряють бюджетні підрахунки, валідацію, endpoint-и й повторну генерацію без справжнього звернення до Gemini:

```bash
python3.13 -m pytest -q
```

## API-контракт

`lib/api-spec/openapi.yaml` — джерело контракту для типізованих frontend hooks. Після його зміни запустіть:

```bash
pnpm --filter @workspace/api-spec run codegen
```
