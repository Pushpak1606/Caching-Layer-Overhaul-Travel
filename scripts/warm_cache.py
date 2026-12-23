"""Warm frequently accessed Redis cache keys before steady-state benchmarking."""

import argparse
import time

import httpx


def warm_cache(base_url: str) -> None:
    languages = ["en", "hi", "gu"]
    hot_package_ids = list(range(1, 21))
    requests_sent = 0
    start = time.perf_counter()

    with httpx.Client(base_url=base_url, timeout=15.0) as client:
        for lang in languages:
            headers = {"Accept-Language": lang}
            client.get("/api/v1/dashboard/summary", headers=headers)
            requests_sent += 1
            client.get("/api/v1/destinations/popular?limit=10", headers=headers)
            requests_sent += 1
            client.get("/api/v1/packages/featured?limit=10", headers=headers)
            requests_sent += 1
            for page in (1, 2):
                client.get(f"/api/v1/packages?page={page}&limit=20", headers=headers)
                requests_sent += 1
            for filter_qs in (
                "min_price=10000&max_price=40000&page=1&limit=20",
                "is_featured=true&sort_by=price&sort_order=asc&page=1&limit=20",
            ):
                client.get(f"/api/v1/packages?{filter_qs}", headers=headers)
                requests_sent += 1
            for pid in hot_package_ids:
                client.get(f"/api/v1/packages/{pid}", headers=headers)
                requests_sent += 1

    elapsed = time.perf_counter() - start
    print(f"Cache warm-up completed: {requests_sent} requests in {elapsed:.2f}s")


def main() -> None:
    parser = argparse.ArgumentParser(description="Warm Redis cache keys.")
    parser.add_argument("--base-url", default="http://localhost:8000", help="API base URL")
    args = parser.parse_args()
    warm_cache(args.base_url)


if __name__ == "__main__":
    main()
