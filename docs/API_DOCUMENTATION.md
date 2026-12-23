# API Documentation

Interactive Swagger UI is available at: **`http://localhost:8000/docs`**  
ReDoc is available at: **`http://localhost:8000/redoc`**

## Common Headers

| Header | Direction | Purpose |
|---|---|---|
| `Accept-Language` | Request | `en` (default), `hi`, `gu`, or regional tags (`hi-IN`, `gu-IN`) |
| `X-API-Key` | Request (Admin) | Required for `POST`, `PATCH`, `DELETE`, and `/internal/*` endpoints |
| `Content-Language` | Response | Resolved response language (`en`, `hi`, `gu`) |
| `Vary` | Response | Always `Accept-Language` |
| `X-Cache` | Response | `HIT`, `MISS`, `BYPASS`, or `ERROR` |
| `X-DB-Queries` | Response | Number of SQL statements executed for this request |

## Endpoints

### System
- `GET /health` — Returns application status (`healthy`, `degraded`, `unhealthy`), database status, and Redis status.

### Destinations
- `GET /api/v1/destinations?page=1&limit=20` — Paginated active destinations ordered by popularity.
- `GET /api/v1/destinations/popular?limit=10` — Top popular destinations.
- `GET /api/v1/destinations/{destination_id}` — Destination details.
- `PATCH /api/v1/destinations/{destination_id}` *(Admin)* — Update destination fields or translations.

### Tour Packages
- `GET /api/v1/packages` — Paginated, filterable listing. Query params:
  - `destination_id`, `min_price`, `max_price`, `duration_days`, `departure_date`, `is_featured`
  - `sort_by` (`price`, `rating`, `departure_date`, `duration_days`, `created_at`, `id`)
  - `sort_order` (`asc`, `desc`), `page`, `limit`
- `GET /api/v1/packages/featured?limit=10` — Featured packages ordered by rating & review count.
- `GET /api/v1/packages/{package_id}` — Individual package details with embedded destination summary.
- `POST /api/v1/packages` *(Admin)* — Create a new package.
- `PATCH /api/v1/packages/{package_id}` *(Admin)* — Update package attributes (including moving destinations).
- `PATCH /api/v1/packages/{package_id}/price` *(Admin)* — Update package price.
- `PATCH /api/v1/packages/{package_id}/seats` *(Admin)* — Update available seats.
- `DELETE /api/v1/packages/{package_id}` *(Admin)* — Delete a package.

### Dashboard & Internal Metrics
- `GET /api/v1/dashboard/summary` — Aggregate counts, available seats, average price, and top 5 destinations.
- `GET /api/v1/internal/cache/stats` *(Admin)* — Per-process cache hits, misses, hit ratio, DB queries/request, and Redis memory usage.
- `POST /api/v1/internal/cache/stats/reset` *(Admin)* — Reset per-process metrics counters.
