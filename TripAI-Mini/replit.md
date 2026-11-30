# TripAI Mini

Ukrainian-language travel planner that generates Gemini itineraries and calculates approximate trip costs.

## Run & Operate

- `artifacts/api-server: API Server` — runs the FastAPI service from `app/main.py` on port 8080
- `artifacts/tripai-mini: web` — runs the React + Vite app
- `python3.13 -m pytest -q` — run backend and budget tests
- `pnpm run typecheck` — check TypeScript workspace packages
- `pnpm --filter @workspace/api-spec run codegen` — regenerate typed API clients after OpenAPI edits
- Required secret for real itinerary generation: `GEMINI_API_KEY`

## Stack

- Python 3.13, FastAPI, Pydantic, Google Gen AI SDK
- React + Vite frontend in the pnpm workspace
- No database in the first version; trip history persistence was optional
- OpenAPI-generated React Query and Zod contracts

## Where things live

- `app/` — FastAPI app, Gemini integration, and budget calculation
- `artifacts/tripai-mini/` — web interface
- `lib/api-spec/openapi.yaml` — API contract source of truth
- `tests/` — backend API and budget tests

## Architecture decisions

- Gemini credentials stay server-side in Replit Secrets or a local untracked `.env`.
- Budget totals are calculated by Python from the structured itinerary, not by the model.
- Trip estimates are approximate; flights are excluded unless a future version receives fare data.

## Product

- Create a day-by-day itinerary for 1–14 days within a chosen city, budget, and currency.
- See approximate costs split into accommodation, meals, transport, activities, and other.
- Regenerate an alternative or a lower-cost route without changing the original request.

## User preferences

- The user requested a milk, beige, soft-pink, light-brown, and dark-brown palette.
- Keep the architecture direct and avoid agents, Docker, and unnecessary integrations.

## Gotchas

- The API service uses the Python app at the repository root; the original TypeScript API scaffold is not its runtime.
- Without `GEMINI_API_KEY`, generation returns a clear configuration error instead of a sample itinerary.
- For a standalone local web build, set `PORT` and `BASE_PATH` when running Vite's build command; FastAPI serves the built app from `/`.

## Pointers

- See the `pnpm-workspace` skill for workspace structure, TypeScript setup, and package details
