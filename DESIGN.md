# Travel Cache Engine — System Design Document

## 1. Project Overview

**Travel Cache Engine** is a backend API for a boutique travel agency specialising in group tours. Built with Python 3.12, FastAPI, PostgreSQL, Redis, and SQLAlchemy 2.x, it demonstrates how a correctness-first **Cache-Aside** Redis caching layer reduces database load, improves response latency, and maintains strong read-after-write consistency across multiple languages (**English**, **Hindi**, and **Gujarati**).

---

## 2. Business Problem

The travel agency's most frequently accessed screens—homepage, popular destinations, tour package listings, featured packages, package details, filtered search, and dashboard statistics—generate repeated read queries against PostgreSQL. Under concurrent load:

- Repeated `COUNT`, `AVG`, `SUM`, `JOIN`, and filtered/sorted queries saturate PostgreSQL CPU and I/O.
- Response times degrade as concurrent users increase.
- Most group-tour reads are repetitive (many travellers viewing the same popular Goa, Kashmir, Kerala, or Dubai packages).
- Writes (price updates, seat availability changes, package creation/deletion, destination edits) are far less frequent than reads, making caching highly effective—**provided stale data is never served after a committed update**.

---

## 3. Functional Requirements

1. **Read Operations (Public)**
   - Travel health check (`GET /health`) reporting app, database, and Redis status.
   - List destinations, popular destinations, and destination details.
   - List tour packages with filtering (`destination_id`, `min_price`, `max_price`, `duration_days`, `departure_date`, `is_featured`), sorting (`price`, `rating`, `departure_date`, `duration_days`, `created_at`), and pagination (`page`, `limit`).
   - List featured tour packages.
   - Retrieve individual tour package details.
   - Retrieve dashboard summary statistics (active packages, active destinations, featured count, total available seats, average price, popular destinations).

2. **Administrative Write Operations (API Key Protected via `X-API-Key`)**
   - Create a tour package.
   - Update a tour package (including destination reassignment and featured status).
   - Update package price.
   - Update package available seats.
   - Delete a tour package.
   - Update destination details.

3. **Caching & Consistency**
   - Feature flag `CACHE_ENABLED=true|false` for fair baseline vs. cached benchmarking.
   - Cache-Aside pattern with Redis.
   - Atomic revision-based invalidation guaranteeing no stale reads after a committed write.
   - Stampede protection for concurrent cache misses.
   - Graceful fallback to PostgreSQL when Redis is unavailable.
   - Internal cache metrics endpoint (`GET /api/v1/internal/cache/stats`, API key protected).

4. **Multilingual Localisation**
   - Support English (`en`), Hindi (`hi`), and Gujarati (`gu`) from day one via `Accept-Language`.
   - Handle regional tags (e.g., `hi-IN`, `gu-IN`, `en-US`) and quality weights (`q=`).
   - Default to `en` when no supported language matches.
   - Zero hard-coded user-facing strings in routes, services, validators, or cache logic.
   - Return `Content-Language` and `Vary: Accept-Language` headers.

---

## 4. Non-Functional Requirements

| Category | Target / Guarantee |
|---|---|
| **Consistency** | A read starting after a committed write must never return an older representation of the resource or related collections. |
| **Availability** | Application remains usable when Redis is down (falls back to PostgreSQL). Returns `503` if PostgreSQL cannot verify freshness. |
| **Security** | Safe JSON serialization (no `pickle`); environment-configured `ADMIN_API_KEY`; no secrets in cache keys or logs. |
| **Localisation** | Full UTF-8 support for Devanagari (Hindi) and Gujarati scripts; strict cross-language cache isolation. |
| **Maintainability** | Modular, synchronous FastAPI + SQLAlchemy 2.x with connection pooling, type annotations, Ruff checks, and clear separation of caching and business logic. |
| **Observability** | Per-request `X-Cache` header (`HIT`, `MISS`, `BYPASS`, `ERROR`), structured metrics, DB query count tracking, Redis latency tracking. |

---

## 5. Existing Architecture Without Caching

When `CACHE_ENABLED=false`, every API request hits PostgreSQL directly.

```mermaid
flowchart LR
    Client["Client (Web / Mobile / k6)"]
    API["FastAPI Application\n(Routes + Services + i18n)"]
    PG[("PostgreSQL 16\n(Source of Truth)")]

    Client -->|"HTTP Request\n(Accept-Language)"| API
    API -->|"SQL Query\n(Indexed)"| PG
    PG -->|"Rows / Aggregates"| API
    API -->|"JSON Response\n(X-Cache: BYPASS)"| Client
```

This baseline is completely fair: it uses proper database indexes, connection pooling, and optimised SQLAlchemy queries with zero artificial delays.

---

## 6. Proposed Architecture With Redis

When `CACHE_ENABLED=true`, FastAPI checks PostgreSQL for the authoritative revision counter, builds a deterministic versioned Redis key, and serves cached JSON on a hit. On a miss, it queries PostgreSQL under a consistent snapshot, acquires a short-lived lock to prevent stampedes, populates Redis, and returns the response.

```mermaid
flowchart LR
    Client["Client (Web / Mobile / k6)"]
    API["FastAPI Application\n(Routes + Services + i18n)"]
    Cache["Cache Service\n(Cache-Aside + Locks + Metrics)"]
    Redis[("Redis 7\n(Versioned JSON Cache)")]
    PG[("PostgreSQL 16\n(Data + Revision Counters)")]

    Client -->|"HTTP Request\n(Accept-Language)"| API
    API -->|"1. Get/Set"| Cache
    Cache -->|"2. Read Revision\n(Tiny PK lookup)"| PG
    Cache -->|"3. GET versioned key"| Redis
    Redis -.->|"HIT: Cached JSON"| Cache
    Cache -.->|"MISS: Lock + Query"| PG
    Cache -->|"4. SETEX + Jitter"| Redis
    API -->|"JSON Response\n(X-Cache: HIT/MISS)"| Client
```

---

## 7. Database Design

### Table 1: `destinations`
| Column | Type | Notes |
|---|---|---|
| `id` | `BIGINT` (PK) | Auto-increment identity |
| `name` | `JSONB` | `{"en": "...", "hi": "...", "gu": "..."}` |
| `state` | `JSONB` | Localised state/region |
| `country` | `JSONB` | Localised country |
| `description` | `JSONB` | Localised description |
| `popularity_score` | `INTEGER` | Non-negative; indexed |
| `is_active` | `BOOLEAN` | Default `true`; indexed |
| `created_at` | `TIMESTAMPTZ` | Timezone-aware |
| `updated_at` | `TIMESTAMPTZ` | Timezone-aware |

### Table 2: `tour_packages`
| Column | Type | Notes |
|---|---|---|
| `id` | `BIGINT` (PK) | Auto-increment identity |
| `package_code` | `VARCHAR(64)` | Unique, indexed |
| `title` | `JSONB` | Localised title |
| `description` | `JSONB` | Localised description |
| `destination_id` | `BIGINT` (FK) | References `destinations.id`; indexed |
| `duration_days` | `INTEGER` | `> 0` |
| `duration_nights` | `INTEGER` | `>= 0` |
| `price` | `NUMERIC(12,2)` | `>= 0`; indexed |
| `total_seats` | `INTEGER` | `> 0` |
| `available_seats` | `INTEGER` | `0 <= available_seats <= total_seats` |
| `rating` | `NUMERIC(3,2)` | `0.00 <= rating <= 5.00` |
| `review_count` | `INTEGER` | `>= 0` |
| `departure_date` | `DATE` | Indexed |
| `return_date` | `DATE` | `return_date > departure_date` |
| `is_featured` | `BOOLEAN` | Default `false`; indexed |
| `is_active` | `BOOLEAN` | Default `true`; indexed |
| `created_at` | `TIMESTAMPTZ` | Timezone-aware |
| `updated_at` | `TIMESTAMPTZ` | Timezone-aware |

### Table 3: `cache_revisions`
Stores durable revision counters updated **atomically inside the same PostgreSQL transaction** as every data mutation.

| Column | Type | Notes |
|---|---|---|
| `scope` | `VARCHAR(64)` (PK) | e.g., `global`, `destinations`, `packages`, `featured`, `dashboard` |
| `revision` | `BIGINT` | Monotonically increasing counter, starts at `1` |
| `updated_at` | `TIMESTAMPTZ` | Last increment timestamp |

Using narrow scopes (`destinations`, `packages`, `featured`, `dashboard`, plus `package:<id>` and `destination:<id>` or `global` fallback) lets us keep unrelated caches warm during writes.

### Why JSONB for Localisable Content?
- Zero extra JOINs when fetching packages or destinations.
- All three languages (`en`, `hi`, `gu`) live in the same row, keeping schema and atomic updates simple.
- UTF-8 native storage in PostgreSQL.

---

## 8. Caching Strategy

### Comparison of Caching Patterns

| Pattern | How It Works | Pros | Cons | Chosen? |
|---|---|---|---|---|
| **Cache-Aside (Lazy Loading)** | App checks cache; on miss, reads DB and populates cache. Writes update DB and invalidate/bump revision. | Simple, explicit, resilient to cache outages, only caches requested data. | First request after write is a miss; requires careful invalidation. | **Yes (Primary)** |
| **Read-Through** | Cache sits inline and transparently fetches from DB on miss. | Simplifies app read code. | Tighter coupling; harder to run custom revision/snapshot logic with standard Redis. | No |
| **Write-Through** | Every write updates DB and cache synchronously. | Cache stays warm after writes. | Adds write latency; caches data that may never be read; complex across filtered lists and aggregates. | No |
| **Write-Behind (Write-Back)** | Writes go to cache first and flush asynchronously to DB. | Very fast writes. | High risk of data loss on cache crash; violates our consistency requirement. | No |

### Why Redis Over an In-Process Python Dictionary?
- **Multi-instance support**: When running multiple Gunicorn/Uvicorn workers or containers, a Python `dict` creates isolated, inconsistent caches per worker. Redis is shared across all instances.
- **Process restarts**: Cache survives application deploys/restarts.
- **Memory management**: Redis enforces eviction policies (`allkeys-lru` / TTL) outside the Python GIL and heap.
- **Atomic primitives**: Redis `SET NX EX` and Lua scripts enable distributed stampede-protection locks.

---

## 9. Cache Key Design

All keys follow a readable, deterministic, versioned namespace pattern:

```text
{namespace}:v1:package:{package_id}:rev:{rev}:lang:{lang}
{namespace}:v1:destination:{destination_id}:rev:{rev}:lang:{lang}
{namespace}:v1:destinations:rev:{rev}:lang:{lang}:filters:{sha256_16}
{namespace}:v1:destinations:popular:rev:{rev}:lang:{lang}:limit:{limit}
{namespace}:v1:packages:rev:{rev}:lang:{lang}:filters:{sha256_16}
{namespace}:v1:featured:rev:{rev}:lang:{lang}:limit:{limit}
{namespace}:v1:dashboard:rev:{rev}:lang:{lang}
```

### Normalization Rules
1. **Language** is normalized to `en`, `hi`, or `gu`.
2. **Filters & Pagination** are sorted alphabetically by key, `Decimal` formatted consistently (e.g., `15000.00`), dates formatted as ISO `YYYY-MM-DD`, `None` omitted, then hashed with SHA-256 (first 16 hex chars) for fixed-length safe keys.
3. **Never used**: `KEYS *`, `FLUSHDB`, `FLUSHALL`, or sensitive data in keys.
4. **Localisation Approach**: We cache **rendered, language-specific responses** (including `lang:{lang}` in the key). Why? Because it avoids re-running translation/formatting logic on every cache hit and keeps responses ready to serialize, while strictly isolating English, Hindi, and Gujarati entries.

---

## 10. Cache Invalidation Strategy

We use **durable, PostgreSQL-backed revision counters** combined with **TTL** as a secondary cleanup mechanism.

```mermaid
sequenceDiagram
    participant C as Client
    participant A as FastAPI
    participant R as Redis
    participant DB as PostgreSQL

    C->>A: GET /packages/101 (Accept-Language: en)
    A->>DB: SELECT revision FROM cache_revisions WHERE scope IN (...)
    DB-->>A: rev = 5
    A->>R: GET travel:v1:package:101:rev:5:lang:en
    R-->>A: HIT (₹15,000)
    A-->>C: 200 OK (₹15,000, X-Cache: HIT)

    Note over C,DB: Admin updates price from ₹15,000 to ₹18,000
    C->>A: PATCH /packages/101/price {price: 18000}
    A->>DB: BEGIN TRANSACTION
    A->>DB: UPDATE tour_packages SET price = 18000 WHERE id = 101
    A->>DB: UPDATE cache_revisions SET revision = revision + 1 WHERE scope IN ('packages','featured','dashboard','package:101')
    A->>DB: COMMIT
    A-->>C: 200 OK (₹18,000)

    Note over C,DB: Immediate next read (no TTL wait!)
    C->>A: GET /packages/101 (Accept-Language: en)
    A->>DB: SELECT revision FROM cache_revisions WHERE scope IN (...)
    DB-->>A: rev = 6
    A->>R: GET travel:v1:package:101:rev:6:lang:en
    R-->>A: MISS
    A->>DB: SELECT package 101 (₹18,000)
    A->>R: SETEX travel:v1:package:101:rev:6:lang:en (₹18,000)
    A-->>C: 200 OK (₹18,000, X-Cache: MISS)
```

### Consistency Guarantee
> **A read that begins after a successful committed update must never return an older representation of the updated resource, including related cached collections and all language variants.**

How we guarantee this:
1. Every write mutates the entity **and** increments all affected `cache_revisions` rows inside the **same PostgreSQL transaction**.
2. Every read fetches the authoritative revision from PostgreSQL **first**.
3. The revision is embedded in the Redis key. Old keys (`rev:5`) become instantly unreachable and expire naturally via TTL.
4. No `DEL` command is required for correctness—even if Redis is down during the write, once Redis recovers, new reads look up `rev:6` and never see `rev:5`.
5. **Version-lookup cost**: Checking `cache_revisions` adds one tiny indexed primary-key lookup (`< 0.5 ms`) per cached read. We explicitly acknowledge and measure this trade-off—cache hits do **not** claim zero database queries, they eliminate the heavy `JOIN`, `FILTER`, `SORT`, `COUNT`, and `AVG` queries.

### In-Flight Request Behavior
If Reader A starts reading `rev:5` *before* Writer B commits `rev:6`, Reader A may complete and return `rev:5` (which was valid when Reader A began). Even if Reader A finishes *after* Writer B commits and writes to Redis, it writes under key `rev:5`—**it can never overwrite `rev:6`**. Every new reader starting after the commit observes `rev:6`.

---

## 11. Cache Hit and Cache Miss Flow

```mermaid
flowchart TD
    Req["Incoming GET Request"] --> Enabled{"CACHE_ENABLED?"}
    Enabled -- "No" --> QueryBypass["Query PostgreSQL\nX-Cache: BYPASS"]
    Enabled -- "Yes" --> GetRev["Fetch Current Revision\nfrom PostgreSQL"]
    GetRev --> DBFail{"PostgreSQL\nReachable?"}
    DBFail -- "No" --> Err503["Return 503\n(No Stale Fallback)"]
    DBFail -- "Yes" --> BuildKey["Build Deterministic\nVersioned Key (incl. lang)"]
    BuildKey --> RedisGet["Redis GET key"]
    RedisGet --> RedisErr{"Redis Error /\nInvalid JSON?"}
    RedisErr -- "Yes" --> FallbackDB["Log Error & Query PostgreSQL\nX-Cache: ERROR"]
    RedisErr -- "No" --> Hit{"Found?"}
    Hit -- "Yes" --> ReturnHit["Record HIT & Return JSON\nX-Cache: HIT"]
    Hit -- "No" --> Lock["Acquire Short-Lived\nStampede Lock (SET NX EX)"]
    Lock --> Recheck{"Double-Check\nRedis GET"}
    Recheck -- "Yes" --> ReturnHit
    Recheck -- "No" --> QueryMiss["Query PostgreSQL\n(Consistent Snapshot)"]
    QueryMiss --> SetRedis["SETEX key with TTL + Jitter\nRelease Lock (Lua Token Check)"]
    SetRedis --> ReturnMiss["Record MISS & Return JSON\nX-Cache: MISS"]
```

---

## 12. TTL Strategy

| Cached Representation | Default TTL | Jitter | Rationale |
|---|---|---|---|
| Destination listing | 1800s (30 min) | ±10% | Rarely changes; safe long TTL |
| Popular destinations | 900s (15 min) | ±10% | Ranking changes infrequently |
| Package details | 300s (5 min) | ±10% | Moderate size, high read frequency |
| Package listing / search | 180s (3 min) | ±10% | Many filter combinations; shorter TTL limits memory growth |
| Featured packages | 300s (5 min) | ±10% | High homepage traffic, bounded list size |
| Dashboard summary | 60s (1 min) | ±10% | Expensive aggregate query; short TTL frees memory quickly |

TTL is strictly a **secondary memory-cleanup mechanism**. It is never relied upon for freshness after updates.

---

## 13. Concurrency Handling (Stampede & Race Prevention)

```mermaid
sequenceDiagram
    participant R1 as Reader 1 (Miss)
    participant R2 as Reader 2 (Miss)
    participant R as Redis
    participant DB as PostgreSQL

    Note over R1,R2: Both request rev:6 simultaneously
    R1->>R: SET lock:key token1 NX EX 3
    R->>R1: OK (Lock Acquired)
    R2->>R: SET lock:key token2 NX EX 3
    R->>R2: NIL (Busy)
    R1->>DB: Query PostgreSQL
    DB-->>R1: Fresh Data
    R1->>R: SETEX key (data) + Lua Release (token1)
    R2->>R: Wait briefly & Double-Check GET key
    R-->>R2: HIT (Populated by Reader 1!)
```

- Locks use **unique UUID tokens** so a slow holder can never delete another request's lock.
- Lock release uses an atomic **Lua compare-and-delete** script.
- Bounded lock TTL (3s) and bounded wait timeout (0.5s) prevent indefinite blocking.
- If the wait times out or Redis fails, the waiting reader falls back safely to PostgreSQL.

---

## 14. Cache Failure Handling

| Failure Scenario | Behavior |
|---|---|
| Redis down at startup | App starts cleanly; health shows `redis: unavailable`; reads hit PostgreSQL. |
| Redis timeout / read error | Logs error, increments `cache_errors`, fetches from PostgreSQL, returns `X-Cache: ERROR`. |
| Redis write error | Logs error, still returns valid PostgreSQL response to client. |
| Corrupted JSON in Redis | Treats as cache miss/error, deletes corrupted key, refetches from PostgreSQL. |
| Redis restarts after DB writes | PostgreSQL revision counter has moved forward; stale old keys are unreachable. |
| PostgreSQL unavailable | Returns HTTP `503 Service Unavailable` with localised message; never serves unverified cache. |

---

## 15. Localisation Architecture

- Translation files live in `app/i18n/locales/{en,hi,gu}.json`.
- `app/i18n/translator.py` parses `Accept-Language` headers (including regional tags like `hi-IN`, `gu-IN`, and quality values like `gu;q=0.9,hi;q=0.8,en;q=0.7`).
- Defaults to `en` when no supported language matches.
- Falls back to English if a specific key is missing in another locale.
- Request validation errors (`RequestValidationError`), HTTP errors, and domain exceptions are all translated before returning.
- Database JSONB columns store `en`, `hi`, and `gu` values, translated via `localize_field(value, lang)`.
- Every response sets `Content-Language: <lang>` and `Vary: Accept-Language`.

---

## 16. Performance Measurement Methodology

- Fair **before-and-after** comparison using `k6` (`grafana/k6`).
- Identical hardware, PostgreSQL dataset (50+ destinations, 10,000 tour packages), indexes, worker count, request distribution, and validation checks.
- Mixed workload:
  - 30% package details (Zipf-like hot/cold distribution)
  - 25% package listings
  - 15% popular destinations
  - 15% featured packages
  - 10% dashboard summary
  - 5% filtered package searches
- All requests rotate across `en`, `hi`, and `gu`.
- Measure: RPS, average/median/P95/P99/max latency, error rate, cache hit ratio, DB queries per request, Redis memory usage.
- Compare cold-cache and warm-cache runs honestly; report any overhead on simple queries.

---

## 17. Testing Strategy

Using **Pytest** + **HTTPX** against **real PostgreSQL and real Redis** (isolated test database and dedicated cache namespace):

1. **Basic caching**: miss→hit lifecycle, TTL verification, key normalization, pagination isolation, no caching of 4xx/5xx.
2. **Invalidation**: every write scenario (create, price, seats, delete, featured, destination update, destination move, multilingual update) + mandatory stale-data proof without waiting for TTL.
3. **Concurrency**: deterministic `threading.Event` / `threading.Barrier` tests reproducing the classic stale-cache-write race, stampede coalescing, and concurrent seat/price updates.
4. **Redis failure & recovery**: simulated outage during read/write, recovery after committed updates, corrupted JSON, PostgreSQL outage (`503`).
5. **Localisation**: `en`, `hi`, `gu`, regional tags, fallback, validation errors, translation key parity, cross-language cache isolation.

---

## 18. Trade-Offs and Assumptions

### Key Trade-Offs
- **Strong consistency vs. absolute zero DB queries**: Reading `cache_revisions` from PostgreSQL adds ~1 tiny PK lookup per cached read, trading a tiny constant cost for a rock-solid guarantee against stale reads.
- **Memory vs. hit rate**: Caching rendered per-language responses uses up to 3× memory compared to language-neutral caching, but speeds up cache hits and simplifies the read path.
- **Redis vs. in-process memory**: Adds network latency (~0.5–1 ms) and infrastructure complexity, in exchange for multi-worker consistency and shared caching.
- **Availability vs. consistency**: When PostgreSQL is down, we return `503` instead of serving stale cached data.

### Assumptions & Limitations
- All writes go through this application API (direct out-of-band SQL updates must also increment `cache_revisions`).
- Single primary PostgreSQL instance is queried for revision checks (no read-replica lag).
- Metrics in `GET /api/v1/internal/cache/stats` are per-process counters suitable for single-worker/demo inspection.
- Admin auth uses a simple environment-configured API key (not full OAuth/JWT).
