# k6 Load Tests

This directory contains the mixed-workload k6 benchmark script (`travel_api.js`).

## Workload Distribution
- 30% `GET /api/v1/packages/{id}` (80% hot packages 1–20, 20% tail packages)
- 25% `GET /api/v1/packages?page={1|2}&limit=20`
- 15% `GET /api/v1/destinations/popular?limit=10`
- 15% `GET /api/v1/packages/featured?limit=10`
- 10% `GET /api/v1/dashboard/summary`
- 5% filtered package searches (`min_price`/`max_price` or `is_featured` + `sort_by=price`)

Every request randomly rotates `Accept-Language` across `en`, `hi`, and `gu`.

## Running via Docker Compose

```powershell
# Baseline (with CACHE_ENABLED=false)
docker compose --profile loadtest run --rm -e VUS=25 -e DURATION=30s k6 run --summary-export=/reports/baseline/summary.json /load_tests/travel_api.js

# Cached (with CACHE_ENABLED=true)
docker compose --profile loadtest run --rm -e VUS=25 -e DURATION=30s k6 run --summary-export=/reports/cached/summary.json /load_tests/travel_api.js
```
