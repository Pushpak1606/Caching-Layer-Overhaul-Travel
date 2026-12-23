# Performance Comparison Report

## 1. Test Objective
Measure the real before-and-after impact of adding a strongly consistent Redis **Cache-Aside** layer (with atomic PostgreSQL revision counters) to the **Travel Cache Engine** API under identical hardware, dataset, indexes, and mixed read workloads.

---

## 2. Test Environment & Hardware Specifications

| Component | Details |
|---|---|
| **OS** | Windows 11 (Docker Desktop 29.10.2) |
| **CPU** | Intel(R) Core(TM) i5-10300H @ 2.50 GHz (4 cores / 8 logical processors) |
| **RAM** | 7.87 GB (~8 GB) |
| **Python** | 3.12 (container `python:3.12-slim`, local venv `3.12.14`) |
| **PostgreSQL** | 16-alpine (`max_connections` default, indexed schema) |
| **Redis** | 7-alpine (`maxmemory 256mb`, `allkeys-lru`) |
| **API Server** | FastAPI + Uvicorn (1 worker, identical for both runs) |
| **Load Generator** | `grafana/k6:0.54.0` |

---

## 3. Dataset & Load Test Configuration

- **Dataset**: 50 destinations, **10,000 tour package departures** (EN/HI/GU JSONB translations), seeded reproducibly with `--seed 42`.
- **Database Fairness**: Proper B-tree indexes exist on `is_active`, `is_featured`, `destination_id`, `price`, `departure_date`, `rating`, and `popularity_score` in **both** runs. Zero artificial delays.
- **k6 Profile**: 25 virtual users (`VUS=25`), 30 seconds (`DURATION=30s`), `50ms` think time (`sleep(0.05)`).
- **Mixed Workload**:
  - 30% `GET /api/v1/packages/{id}` (80% hot packages 1–20, 20% tail packages 21–220)
  - 25% `GET /api/v1/packages?page={1|2}&limit=20`
  - 15% `GET /api/v1/destinations/popular?limit=10`
  - 15% `GET /api/v1/packages/featured?limit=10`
  - 10% `GET /api/v1/dashboard/summary`
  - 5% filtered package searches (`min_price`/`max_price` or `is_featured` + `sort_by=price`)
- **Languages**: Randomly rotated across `en`, `hi`, and `gu` on every request.
- **Validation**: Every request checked HTTP `200`, schema fields, and `Content-Language`/`language` match.

---

## 4. Measured Results Comparison (Baseline vs. Warm Cache)

| Metric | Without Cache (`CACHE_ENABLED=false`) | With Cache (`CACHE_ENABLED=true`, Warm) | Change |
|---|---:|---:|---:|
| **Total requests** | 949 | 6,266 | +560.27% |
| **Checks passed** | 100.00% (2,847 / 2,847) | 100.00% (18,798 / 18,798) | 0.00% |
| **Error rate** | 0.00% | 0.00% | 0.00% |
| **Average response time** | 766.33 ms | 69.23 ms | **−90.97%** |
| **Median response time** | 395.36 ms | 65.50 ms | **−83.43%** |
| **P90 latency** | 2,197.59 ms | 95.81 ms | **−95.64%** |
| **P95 latency** | 2,579.27 ms | 110.31 ms | **−95.72%** |
| **P99 latency** | 3,144.52 ms | 141.83 ms | **−95.49%** |
| **Max response time** | 3,724.59 ms | 419.88 ms | **−88.73%** |
| **Requests per second (RPS)** | 29.55 req/s | 207.37 req/s | **+601.76%** (7.02×) |
| **Total DB queries** | 1,691 | 6,442* | — |
| **DB queries per request** | 1.782 | 1.028 | **−42.31%** |
| **Cache hit ratio** | 0.00% (bypassed) | **94.60%** (6,099 hits / 348 misses) | — |
| **Avg Redis op duration** | — | 3.381 ms | — |
| **Redis used memory** | 1.22M (idle) | **2.15M** | +0.93M |

*\*In cached mode, 1.00 DB query per request is the tiny indexed primary-key lookup against `cache_revisions` used to guarantee strong read-after-write consistency. Heavy `JOIN`, `COUNT`, `AVG`, `SUM`, `ORDER BY`, and filter queries dropped from **1,691 heavy queries in 949 requests** to only **~176 heavy queries in 6,266 requests**.*

### Cold-Cache Run (`CACHE_ENABLED=true`, Empty Redis DB 0)

| Metric | Cold Cache Value |
|---|---:|
| Total requests | 5,708 |
| Requests per second (RPS) | 189.77 req/s |
| Average response time | 80.74 ms |
| Median response time | 65.96 ms |
| P95 latency | 124.83 ms |
| P99 latency | 392.78 ms |
| Cache hit ratio | 85.73% (5,348 hits / 890 misses) |
| DB queries per request | 1.069 |
| Redis used memory | 1.86M |

Even starting from an empty Redis instance, the Cache-Aside layer rapidly warmed popular keys and achieved **189.77 RPS** and **85.73% hit ratio** within 30 seconds.

---

## 5. Comparison Chart

![Benchmark Comparison](../reports/comparison/benchmark_comparison.png)

Generated automatically by:
```powershell
python -m scripts.compare_benchmarks --baseline reports/baseline/summary.json --cached reports/cached/summary.json --baseline-stats reports/baseline/stats.json --cached-stats reports/cached/stats.json
```

Raw artifacts:
- `reports/baseline/summary.json`, `reports/baseline/stats.json`
- `reports/cached/summary.json`, `reports/cached/stats.json`
- `reports/cached/cold_summary.json`, `reports/cached/cold_stats.json`
- `reports/comparison/comparison.json`

---

## 6. Formulas Used

- **Latency reduction %**: `((baseline_latency - cached_latency) / baseline_latency) × 100`
  - Avg: `((766.33 - 69.23) / 766.33) × 100 = 90.97%`
  - P95: `((2579.27 - 110.31) / 2579.27) × 100 = 95.72%`
  - P99: `((3144.52 - 141.83) / 3144.52) × 100 = 95.49%`
- **Throughput improvement %**: `((cached_rps - baseline_rps) / baseline_rps) × 100`
  - RPS: `((207.37 - 29.55) / 29.55) × 100 = 601.76%`
- **DB query reduction %**: `((baseline_qpr - cached_qpr) / baseline_qpr) × 100`
  - QPR: `((1.782 - 1.028) / 1.782) × 100 = 42.31%`

---

## 7. Interpretation & Bottlenecks

1. **Why throughput jumped 7×**: Without caching, `GET /api/v1/dashboard/summary` (full-table aggregates over 10,000 rows), `GET /api/v1/packages` (`COUNT(*)` + `JOIN` + `OFFSET`/`LIMIT`), and `GET /api/v1/packages/featured` (multi-column sort + `JOIN`) competed for PostgreSQL CPU and the single Uvicorn worker's threadpool. Caching cut average waiting time from **761.47 ms → 67.37 ms**.
2. **Why P95/P99 dropped ~95.5%**: Under baseline load, queuing pushed tail latency past **3.1 seconds**. With Redis serving 94.6% of lookups, tail latency flattened to **141.83 ms**.
3. **Why cached mode still shows `~1.03` DB queries/req**: Every cached read executes one tiny primary-key lookup on `cache_revisions` to guarantee **zero stale data after committed writes**. That is an intentional correctness-over-zero-SQL trade-off.
4. **Current bottleneck in cached mode**: With Redis handling data, the next ceiling is the single Uvicorn worker process (`--workers 1`) and the per-request Docker-network round-trip to PostgreSQL (`cache_revisions`) + Redis (~3.4 ms avg op time). Running multiple workers behind a reverse proxy or batching revision reads in Redis Pub/Sub (if eventual consistency were acceptable) would scale further.
5. **Memory trade-off**: Caching 10,000-package slices in 3 languages only used **0.93 MB** of extra Redis memory (`1.22M → 2.15M`).

---

## 8. Limitations
- Benchmarks ran on a single local laptop with Docker Desktop running PostgreSQL, Redis, FastAPI, and k6 simultaneously (shared CPU/memory).
- Single Uvicorn worker (`--workers 1`) was used to keep per-process metrics exact and comparisons deterministic.
- Single 30-second run per mode (baseline, cold, warm); production sizing should also measure multi-minute steady-state runs.
