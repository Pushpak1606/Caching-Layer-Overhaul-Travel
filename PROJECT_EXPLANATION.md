# Project Explanation — Beginner-Friendly Guide

This document explains **Travel Cache Engine** in plain English so you can confidently present it during your internship review.

---

## Core Concepts Made Simple

1. **What is caching?** Saving the result of expensive work (like a database query) in a fast place so the next request gets it quickly.
2. **Why is caching required?** Our travel agency's homepage, listings, and dashboard run the same heavy PostgreSQL queries thousands of times. Without caching, the database slows down.
3. **What is Redis?** An ultra-fast in-memory key-value data store.
4. **How does Redis differ from PostgreSQL?** PostgreSQL is our permanent **source of truth** on disk (with ACID transactions and constraints). Redis stores temporary **copies** in RAM for speed.
5. **What is a cache hit?** The requested data was already in Redis (`X-Cache: HIT`).
6. **What is a cache miss?** The data was not in Redis yet, so we queried PostgreSQL and saved it in Redis (`X-Cache: MISS`).
7. **How does Cache-Aside work?** The app checks Redis first. On a miss, it loads from PostgreSQL and stores the result in Redis.
8. **What does TTL mean?** *Time To Live* — how many seconds Redis keeps a key before automatically deleting it.
9. **What is cache invalidation?** Making sure old cached copies stop being served when the underlying data changes.
10. **What is stale data?** Old, outdated data returned from cache after the database has already been updated (e.g., showing ₹15,000 after an admin changed it to ₹18,000).
11. **What is a cache stampede?** When a popular key misses/expires and 100 users hit PostgreSQL at the exact same millisecond.
12. **What is cache warming?** Pre-loading popular endpoints into Redis before users arrive (`scripts/warm_cache.py`).
13. **How does revision-based invalidation work?** PostgreSQL stores a counter (`cache_revisions`). Every write increments the counter inside the same transaction. Every read includes the counter in the Redis key (`...:rev:5:lang:en`). When the counter becomes `6`, the old key `rev:5` is immediately ignored.
14. **How is Redis failure handled?** If Redis is down, `CacheService` logs the error and falls back to PostgreSQL (`X-Cache: ERROR`). Users still get accurate responses.
15. **How does multilingual caching work?** We include `:lang:en`, `:lang:hi`, or `:lang:gu` in every cache key so Hindi or Gujarati responses are never served to an English user.
16. **How is database consistency maintained?** Every write updates data and increments `cache_revisions` atomically in one transaction.
17. **How does k6 load testing work?** k6 simulates many virtual users sending realistic mixed requests simultaneously and measures latency and throughput.
18. **What do P95 and P99 latency mean?** P95 means 95% of requests finished faster than this number. P99 captures the slowest 1% (tail latency).
19. **What is throughput?** Requests per second (RPS) that the server can handle.
20. **How are performance improvements calculated?**
    - Latency reduction: `((baseline - cached) / baseline) × 100`
    - Throughput improvement: `((cached - baseline) / baseline) × 100`

---

## Request Lifecycle (Actual Files)

1. `app/main.py` — Middleware parses `Accept-Language`, resets `db_query_counter`, times the request, and attaches `Content-Language`, `Vary`, and `X-DB-Queries`.
2. `app/api/packages.py` — Route validates query params and calls `package_service`.
3. `app/services/package_service.py` — Checks `CACHE_ENABLED`, queries `get_combined_revision()` in `app/cache/invalidation.py`, builds key with `build_cache_key()` in `app/cache/cache_keys.py`, and calls `cache_service.get_or_set()`.
4. `app/cache/cache_service.py` — Checks Redis via `app/cache/redis_client.py`. On a miss, acquires a short-lived lock, queries PostgreSQL, serializes safely via `app/utils/formatting.py`, saves with jittered TTL, and records metrics in `app/cache/metrics.py`.
5. `app/i18n/translator.py` — Loads `en.json`, `hi.json`, `gu.json` and translates both messages and JSONB database fields.

---

## 30 Internship Review Questions & Short Answers

1. **Why Cache-Aside instead of Write-Through?** Cache-Aside is simpler, only caches data people actually read, and survives Redis outages gracefully.
2. **Why Redis instead of a Python `dict`?** A Python `dict` isn't shared across multiple workers/containers and is lost on restart.
3. **What guarantees no stale data?** Atomic revision counters in PostgreSQL incremented inside the write transaction.
4. **Why isn't TTL enough?** Because between a write and TTL expiration, clients would see outdated prices/seats.
5. **Does a cache hit execute zero SQL?** No—it executes one tiny primary-key lookup on `cache_revisions` to verify freshness.
6. **Why accept that tiny lookup?** It guarantees strong read-after-write consistency while eliminating expensive `JOIN`, `FILTER`, `COUNT`, and `AVG` queries.
7. **How do you prevent the stale-reader overwrite race?** A slow reader writes to `rev:old`, while new readers look up `rev:new`.
8. **How do you stop cache stampedes?** Per-key Redis lock (`SET NX EX`) with unique UUID token, double-check after lock, and bounded wait.
9. **Why Lua script for lock release?** To make compare-and-delete atomic so a slow worker can't delete another worker's lock.
10. **What happens if Redis crashes during a price update?** PostgreSQL still commits the update and bumps the revision; after recovery, Redis only serves the new revision.
11. **What happens if PostgreSQL crashes?** We return `503 Service Unavailable` instead of serving unverified possibly stale data.
12. **Why no `pickle` in Redis?** `pickle` is unsafe against arbitrary code execution and language-locked; UTF-8 JSON is safe and inspectable.
13. **Why no `KEYS *` or `FLUSHDB` in request paths?** They block the single-threaded Redis event loop and hurt latency.
14. **How do you serialize `Decimal` safely?** Converted to fixed two-decimal strings (`"15000.00"`) so floating-point precision is never lost.
15. **Why include TTL jitter (±10%)?** To spread out key expirations so everything doesn't expire at the exact same second.
16. **Why cache rendered language responses?** Faster cache hits (no re-translation), strict isolation via `:lang:` in the key.
17. **How do you handle `hi-IN` headers?** `normalize_language()` splits on `-`, respects `q=` weights, and defaults to `en`.
18. **How do you handle a missing translation key?** Falls back to English first, then the key itself.
19. **Why `Vary: Accept-Language`?** Tells HTTP clients/proxies that the response depends on the language header.
20. **How are destination updates reflected in package responses?** Updating a destination bumps `destinations`, which is included in package revision calculations.
21. **What if a package moves from Destination A to Destination B?** `invalidate_package_scopes()` bumps both `destination:A` and `destination:B`.
22. **Why use JSONB for multilingual fields?** Keeps all three translations in the same row with zero extra JOINs.
23. **How do you keep benchmarks fair?** Same dataset, indexes, worker count, hardware, and workload—only `CACHE_ENABLED` changes.
24. **Why test with `threading.Event` instead of `time.sleep`?** Events deterministically reproduce race conditions every single run.
25. **Why run `pytest` against real Postgres and Redis?** Mocks can't catch real transaction, lock, TTL, or serialization bugs.
26. **What is the purpose of `X-Cache`?** Gives instant visibility into whether a response was `HIT`, `MISS`, `BYPASS`, or `ERROR`.
27. **Are cache metrics shared across workers?** No, they are per-process counters suitable for single-worker demos.
28. **Why is `ADMIN_API_KEY` read from env?** Never hard-code secrets in source control.
29. **What limits this design?** Direct out-of-band SQL writes bypass `cache_revisions` unless they also bump the counter.
30. **What would you add in production?** Read replicas, Prometheus/Grafana shared metrics, and JWT/OAuth2 admin authentication.

---

## Two-Minute Mentor Pitch

"For Stage 3, I built **Travel Cache Engine**, a FastAPI, PostgreSQL, and Redis backend for a boutique group-tour agency with 50 destinations and 10,000 multilingual packages in English, Hindi, and Gujarati. I implemented a **Cache-Aside** Redis layer using **atomic PostgreSQL revision counters** so that every write—like changing a package price from ₹15,000 to ₹18,000—instantly invalidates every dependent detail, list, featured view, dashboard aggregate, and language variant without waiting for TTL expiration. I also added per-key Lua-guarded stampede locks, graceful Redis outage fallback, deterministic concurrency tests proving stale writers cannot overwrite newer revisions, and fair before-and-after k6 benchmarks comparing `CACHE_ENABLED=false` versus `CACHE_ENABLED=true`."
