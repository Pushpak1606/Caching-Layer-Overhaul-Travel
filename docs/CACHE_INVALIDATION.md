# Cache Invalidation Strategy

This document explains how **Travel Cache Engine** guarantees that **no stale data is served after a committed write**, including across related lists, filtered queries, aggregates, and all three languages (`en`, `hi`, `gu`).

---

## 1. Core Design: Atomic PostgreSQL Revision Counters

Instead of relying solely on TTL expiration or fragile `DEL` commands after a commit, we maintain durable revision counters in PostgreSQL table `cache_revisions`:

| Scope | What It Guards |
|---|---|
| `destinations` | Destination listings, popular destinations, and embedded destination metadata inside packages |
| `packages` | Package listings, filtered searches, and featured lists |
| `featured` | Featured packages collection |
| `dashboard` | Dashboard summary statistics |
| `package:{id}` | Individual tour package details |
| `destination:{id}` | Individual destination details and destination-filtered listings |

### How Every Write Invalidates Dependent Caches

Inside the **same PostgreSQL transaction** as the business mutation:
1. Update/insert/delete the row in `tour_packages` or `destinations`.
2. Execute `INSERT ... ON CONFLICT (scope) DO UPDATE SET revision = cache_revisions.revision + 1` for every affected scope.
3. Commit the transaction atomically.

If the transaction rolls back (e.g., constraint error, duplicate `package_code`, validation failure), the revision counter is **also rolled back**—zero partial invalidation.

---

## 2. Dependency & Invalidation Matrix

| Operation | Scopes Bumped | Affected Cached Data |
|---|---|---|
| Create package | `package:{id}`, `packages`, `featured`, `dashboard`, `destination:{dest_id}` | Listings, featured, dashboard, destination-filtered lists |
| Update price | `package:{id}`, `packages`, `featured`, `dashboard`, `destination:{dest_id}` | Package details, listings, price-filtered searches, featured, dashboard, all languages |
| Update seats | `package:{id}`, `packages`, `featured`, `dashboard`, `destination:{dest_id}` | Package details, listings, featured, dashboard, all languages |
| Delete package | `package:{id}`, `packages`, `featured`, `dashboard`, `destination:{dest_id}` | Details (now 404), listings, featured, dashboard, all languages |
| Change featured status | `package:{id}`, `packages`, `featured`, `dashboard`, `destination:{dest_id}` | Featured list, details, listings, dashboard |
| Update destination | `destination:{id}`, `destinations`, `packages`, `featured`, `dashboard` | Destination details, listings, popular, all packages embedding that destination |
| Change package destination | `package:{id}`, `packages`, `featured`, `dashboard`, `destination:{old}`, `destination:{new}` | Both old and new destination-filtered package lists |
| Update translations | Same as entity update | All three language variants (`en`, `hi`, `gu`) |

---

## 3. Sequence Diagram: Cache Hit → Update → Immediate Fresh Read

```mermaid
sequenceDiagram
    participant C as Client
    participant A as FastAPI
    participant R as Redis
    participant DB as PostgreSQL

    C->>A: GET /api/v1/packages/1 (en)
    A->>DB: SELECT revision FROM cache_revisions
    DB-->>A: rev = 2
    A->>R: GET travel:v1:package:1:rev:2:lang:en
    R-->>A: HIT (₹15,000.00)
    A-->>C: 200 OK (X-Cache: HIT, price=15000.00)

    Note over C,DB: Admin updates price to ₹18,000.00
    C->>A: PATCH /api/v1/packages/1/price {price: 18000}
    A->>DB: BEGIN
    A->>DB: UPDATE tour_packages SET price=18000 WHERE id=1
    A->>DB: UPSERT cache_revisions (+1 for package:1, packages, featured, dashboard, destination:*)
    A->>DB: COMMIT
    A-->>C: 200 OK (price=18000.00)

    Note over C,DB: Immediate next request (0ms wait, no TTL expiry)
    C->>A: GET /api/v1/packages/1 (en)
    A->>DB: SELECT revision FROM cache_revisions
    DB-->>A: rev = 3
    A->>R: GET travel:v1:package:1:rev:3:lang:en
    R-->>A: MISS
    A->>DB: SELECT package 1 (₹18,000.00)
    A->>R: SETEX travel:v1:package:1:rev:3:lang:en
    A-->>C: 200 OK (X-Cache: MISS, price=18000.00)
```

---

## 4. Why TTL Alone Is Insufficient

If we relied only on a 300-second TTL, an admin changing a package price from ₹15,000 to ₹18,000 would expose customers to the **old price for up to 5 minutes**. TTL is used strictly to expire unreachable old revision keys and bound Redis memory.

---

## 5. Preventing Stale Cache Repopulation

In classic Cache-Aside with `DEL`, this race condition causes persistent stale data:
1. Reader A reads old value (`₹15,000`) from DB.
2. Writer B commits new value (`₹18,000`) and calls `DEL key`.
3. Reader A writes old value (`₹15,000`) back into Redis!

With **revisioned keys**:
- Reader A read `rev:2` and writes only to `...:rev:2:lang:en`.
- Writer B committed `rev:3`.
- Every subsequent reader queries `...:rev:3:lang:en`.
- Reader A **cannot overwrite** `rev:3`.

This exact race is tested deterministically with `threading.Event` in `tests/test_concurrency.py::test_stale_reader_cannot_overwrite_newer_revision`.

---

## 6. Redis Outage & Recovery Behavior

- If Redis goes down during a write, PostgreSQL still commits the data mutation and revision bump.
- During the outage, reads return `X-Cache: ERROR` directly from PostgreSQL.
- When Redis comes back online—even with stale `rev:2` keys still in memory—new reads ask for `rev:3`, miss, and populate fresh data.

---

## 7. Multi-Language Consistency

Every cache key includes `:lang:{en|hi|gu}` and `:rev:{rev}`. Because bumping the revision increments the numeric `rev` shared across all languages, **a single atomic database update invalidates English, Hindi, and Gujarati entries simultaneously**.

---

## 8. Limitations & Assumptions

- All writes must flow through this API (direct manual SQL updates must also increment `cache_revisions`).
- Adds one small indexed primary-key lookup against PostgreSQL per cached read.
- Assumes reads check the primary PostgreSQL node for revision counters.
