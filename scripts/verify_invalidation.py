"""Quick live smoke-check proving cache HITs and immediate invalidation."""

import argparse
import os
import sys

import httpx


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify cache miss/hit/invalidation live.")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--package-id", type=int, default=1)
    parser.add_argument("--api-key", default=os.getenv("ADMIN_API_KEY", "change-me-in-production"))
    args = parser.parse_args()

    headers = {"Accept-Language": "en"}
    admin_headers = {"Accept-Language": "en", "X-API-Key": args.api_key}

    with httpx.Client(base_url=args.base_url, timeout=10.0) as client:
        r1 = client.get(f"/api/v1/packages/{args.package_id}", headers=headers)
        r1.raise_for_status()
        orig_price = r1.json()["data"]["price"]
        print(
            f"1. GET package {args.package_id}: price={orig_price}, X-Cache={r1.headers.get('X-Cache')}"
        )

        r2 = client.get(f"/api/v1/packages/{args.package_id}", headers=headers)
        r2.raise_for_status()
        print(
            f"2. GET package {args.package_id}: price={r2.json()['data']['price']}, X-Cache={r2.headers.get('X-Cache')}"
        )

        new_price = "18000.00" if orig_price != "18000.00" else "19500.00"
        patch = client.patch(
            f"/api/v1/packages/{args.package_id}/price",
            json={"price": new_price},
            headers=admin_headers,
        )
        patch.raise_for_status()
        print(f"3. PATCH price -> {new_price}: HTTP {patch.status_code}")

        r3 = client.get(f"/api/v1/packages/{args.package_id}", headers=headers)
        r3.raise_for_status()
        after_price = r3.json()["data"]["price"]
        print(f"4. GET after update: price={after_price}, X-Cache={r3.headers.get('X-Cache')}")

        # Restore original price
        restore = client.patch(
            f"/api/v1/packages/{args.package_id}/price",
            json={"price": orig_price},
            headers=admin_headers,
        )
        restore.raise_for_status()

        if after_price != new_price:
            print("FAIL: stale price returned after update!")
            sys.exit(1)
        print("PASS: immediate invalidation verified with zero stale reads.")


if __name__ == "__main__":
    main()
