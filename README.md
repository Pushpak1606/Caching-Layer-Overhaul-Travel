# Travel Cache Engine — Caching Layer Overhaul

A production-style Python backend for a boutique group-tour travel agency demonstrating **strongly consistent Redis Cache-Aside caching**, **atomic PostgreSQL revision-based invalidation**, **EN/HI/GU localisation**, and **measured before-and-after k6 load-test results**.

> **Stage 3 Internship Assignment:** System Design & Performance

---

## Key Highlights

- **Cache-Aside with Redis 7** — JSON serialization (no `pickle`), deterministic SHA-256 filter fingerprints, jittered TTLs, reusable connection pool, and `X-Cache` / `X-DB-Queries` headers.
- **Zero Stale Data After Committed Writes** — Durable PostgreSQL `cache_revisions` counters updated **inside the same transaction** as every mutation. No waiting for TTL expiration.
- **Stampede & Race Protection** — Per-key Redis locks (`SET NX EX`) with unique UUID tokens and atomic Lua compare-and-delete release, plus deterministic `threading.Event` race tests.
- **Graceful Redis Outage Fallback** — Falls back cleanly to PostgreSQL when Redis is unavailable (`X-Cache: ERROR`), returns `503` when PostgreSQL cannot verify freshness.
- **Multilingual from Day One (EN / HI / GU)** — Full UTF-8 support for English (`en`), Hindi (`hi`), and Gujarati (`gu`) via `Accept-Language`, JSON catalogs, and JSONB columns with strict cross-language cache isolation.
- **Verified Before-and-After Performance** — **−90.97%** avg latency, **−95.72%** P95 latency, **+601.76%** throughput (7.02×), **94.60%** cache hit ratio under k6.

---

## Architecture Overview

```mermaid
flowchart LR
    Client["Client (Web / Mobile / k6)"]
    API["FastAPI Application\n(Routes + Services + i18n)"]
    Cache["Cache Service\n(Cache-Aside + Stampede Lock)"]
    Redis[("Redis 7\n(Versioned JSON Cache)")]
    PG[("PostgreSQL 16\n(Data + cache_revisions)")]

    Client -->|"HTTP Request (Accept-Language)"| API
    API --> Cache
    Cache -->|"1. Read revision"| PG
    Cache -->|"2. GET versioned key"| Redis
    Cache -.->|"On MISS: Query"| PG
    Cache -.->|"3. SETEX + Jitter"| Redis
    API -->|"JSON (X-Cache, Content-Language)"| Client
```

See [DESIGN.md](DESIGN.md) for all 5 Mermaid diagrams and trade-off analysis, and [docs/CACHE_INVALIDATION.md](docs/CACHE_INVALIDATION.md) for the complete invalidation matrix.

---

## Technology Stack

Python 3.12 · FastAPI · PostgreSQL 16 · Redis 7 · SQLAlchemy 2.x · Psycopg 3 · Alembic · Pydantic v2 · Faker · Pytest + pytest-html · HTTPX · k6 · Docker Compose · Ruff · Matplotlib

---

## Verified Benchmark Results (25 VUs, 30s, 10,000 Packages)

| Metric | Without Cache (`CACHE_ENABLED=false`) | With Cache (`CACHE_ENABLED=true`, Warm) | Change |
|---|---:|---:|---:|
| Total Requests | 949 | 6,266 | +560.27% |
| Average Latency | 766.33 ms | 69.23 ms | **−90.97%** |
| Median Latency | 395.36 ms | 65.50 ms | **−83.43%** |
| P95 Latency | 2,579.27 ms | 110.31 ms | **−95.72%** |
| P99 Latency | 3,144.52 ms | 141.83 ms | **−95.49%** |
| Throughput (RPS) | 29.55 req/s | 207.37 req/s | **+601.76%** |
| Error Rate | 0.00% | 0.00% | 0.00% |
| DB Queries / Request | 1.782 | 1.028 | **−42.31%** |
| Cache Hit Ratio | 0.00% | **94.60%** | — |

See full details and cold-cache measurements in [docs/PERFORMANCE_REPORT.md](docs/PERFORMANCE_REPORT.md).

![Benchmark Comparison](reports/comparison/benchmark_comparison.png)

---

## Quick Start (Docker Compose + PowerShell)

### 1. Start PostgreSQL, Redis, and FastAPI (runs migrations automatically)
```powershell
docker compose up -d --build
```

### 2. Seed 50 destinations & 10,000 multilingual tour packages
```powershell
docker compose exec app python -m scripts.seed_data --packages 10000 --seed 42
```

### 3. Verify health and Swagger UI
- Health check: `http://localhost:8000/health`
- Swagger UI: `http://localhost:8000/docs`

### 4. Demonstrate cache MISS → HIT and immediate invalidation
```powershell
curl.exe -i http://localhost:8000/api/v1/packages/1
curl.exe -i http://localhost:8000/api/v1/packages/1
python -m scripts.verify_invalidation --package-id 1
```

### 5. Demonstrate EN / HI / GU localisation
```powershell
curl.exe -H "Accept-Language: en" http://localhost:8000/api/v1/packages/1
curl.exe -H "Accept-Language: hi" http://localhost:8000/api/v1/packages/1
curl.exe -H "Accept-Language: gu" http://localhost:8000/api/v1/packages/1
```

---

## Switching Between Baseline and Cached Modes

```powershell
# Disable caching (baseline)
$env:CACHE_ENABLED="false"
docker compose up -d app

# Enable caching
$env:CACHE_ENABLED="true"
docker compose up -d app
```

---

## Running Automated Tests & Linting

```powershell
# Local Python 3.12 venv (with Docker Postgres & Redis running)
.\.venv\Scripts\python.exe -m pytest --html=reports/test_report.html --self-contained-html
.\.venv\Scripts\ruff.exe check app scripts tests --select E,F,I,W,B,UP --ignore B008,E501
```

**Latest result:** `25 passed in 5.36s` (report saved to `reports/test_report.html`).

---

## Running k6 Load Benchmarks

```powershell
# Baseline
$env:CACHE_ENABLED="false"; docker compose up -d app
docker compose --profile loadtest run --rm -e VUS=25 -e DURATION=30s k6 run --summary-export=/reports/baseline/summary.json /load_tests/travel_api.js

# Cached (warm)
$env:CACHE_ENABLED="true"; docker compose up -d app
.\.venv\Scripts\python.exe -m scripts.warm_cache --base-url http://localhost:8000
docker compose --profile loadtest run --rm -e VUS=25 -e DURATION=30s k6 run --summary-export=/reports/cached/summary.json /load_tests/travel_api.js

# Compare & generate chart
.\.venv\Scripts\python.exe -m scripts.compare_benchmarks --baseline reports/baseline/summary.json --cached reports/cached/summary.json --baseline-stats reports/baseline/stats.json --cached-stats reports/cached/stats.json
```

---

## Cache Key Format

```text
travel:v1:package:101:rev:5:lang:en
travel:v1:packages:rev:12:lang:hi:filters:<sha256_16>
travel:v1:featured:rev:12:lang:gu:filters:<sha256_16>
travel:v1:destinations:popular:rev:8:lang:en:filters:<sha256_16>
travel:v1:dashboard:rev:15:lang:en
```

---

## Documentation Index

| File | Description |
|---|---|
| [DESIGN.md](DESIGN.md) | Full system design doc with 5 Mermaid diagrams & trade-offs |
| [TASKS.md](TASKS.md) | Phase-by-phase implementation checklist |
| [docs/CACHE_INVALIDATION.md](docs/CACHE_INVALIDATION.md) | Invalidation matrix, race prevention & sequence diagram |
| [docs/PERFORMANCE_REPORT.md](docs/PERFORMANCE_REPORT.md) | Complete k6 benchmark report & formulas |
| [docs/API_DOCUMENTATION.md](docs/API_DOCUMENTATION.md) | Endpoint & header reference |
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | 3–5 minute live demonstration script |
| [PROJECT_EXPLANATION.md](PROJECT_EXPLANATION.md) | Beginner-friendly guide, 30 Q&As & 2-min mentor pitch |
| `reports/test_report.html` | Self-contained Pytest HTML test report |

---

## API Endpoints Summary

- `GET /health`
- `GET /api/v1/destinations`, `/popular`, `/{destination_id}`, `PATCH /{destination_id}` *(Admin)*
- `GET /api/v1/packages`, `/featured`, `/{package_id}`
- `POST /api/v1/packages`, `PATCH /{package_id}`, `PATCH /{package_id}/price`, `PATCH /{package_id}/seats`, `DELETE /{package_id}` *(Admin)*
- `GET /api/v1/dashboard/summary`
- `GET /api/v1/internal/cache/stats`, `POST /api/v1/internal/cache/stats/reset` *(Admin)*

Admin endpoints require header `X-API-Key: <ADMIN_API_KEY>` (configured via `.env`).
