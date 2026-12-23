import http from "k6/http";
import { check, sleep } from "k6";

const BASE_URL = __ENV.BASE_URL || "http://localhost:8000";
const VUS = Number(__ENV.VUS || 20);
const DURATION = __ENV.DURATION || "45s";

// Hot package IDs represent popular group tours receiving the majority of traffic.
const HOT_PACKAGES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20];
const LANGUAGES = ["en", "hi", "gu"];

export const options = {
  vus: VUS,
  duration: DURATION,
  summaryTrendStats: ["avg", "min", "med", "max", "p(90)", "p(95)", "p(99)"],
  thresholds: {
    http_req_failed: ["rate<0.05"],
  },
};

function pick(arr) {
  return arr[Math.floor(Math.random() * arr.length)];
}

export default function () {
  const lang = pick(LANGUAGES);
  const headers = { "Accept-Language": lang };
  const roll = Math.random();
  let res;

  if (roll < 0.30) {
    // 30% package details (80% hot / 20% tail)
    const pkgId = Math.random() < 0.8 ? pick(HOT_PACKAGES) : 21 + Math.floor(Math.random() * 200);
    res = http.get(`${BASE_URL}/api/v1/packages/${pkgId}`, { headers, tags: { endpoint: "package_detail" } });
    check(res, {
      "status is 200": (r) => r.status === 200,
      "has package price": (r) => r.json("data.price") !== undefined,
      "correct language": (r) => r.json("language") === lang,
    });
  } else if (roll < 0.55) {
    // 25% package listing
    const page = Math.random() < 0.7 ? 1 : 2;
    res = http.get(`${BASE_URL}/api/v1/packages?page=${page}&limit=20`, { headers, tags: { endpoint: "package_list" } });
    check(res, {
      "status is 200": (r) => r.status === 200,
      "has items array": (r) => Array.isArray(r.json("data.items")),
      "correct language": (r) => r.json("language") === lang,
    });
  } else if (roll < 0.70) {
    // 15% popular destinations
    res = http.get(`${BASE_URL}/api/v1/destinations/popular?limit=10`, { headers, tags: { endpoint: "popular_destinations" } });
    check(res, {
      "status is 200": (r) => r.status === 200,
      "has destinations": (r) => Array.isArray(r.json("data")),
      "correct language": (r) => r.json("language") === lang,
    });
  } else if (roll < 0.85) {
    // 15% featured packages
    res = http.get(`${BASE_URL}/api/v1/packages/featured?limit=10`, { headers, tags: { endpoint: "featured_packages" } });
    check(res, {
      "status is 200": (r) => r.status === 200,
      "has featured items": (r) => Array.isArray(r.json("data")),
      "correct language": (r) => r.json("language") === lang,
    });
  } else if (roll < 0.95) {
    // 10% dashboard summary
    res = http.get(`${BASE_URL}/api/v1/dashboard/summary`, { headers, tags: { endpoint: "dashboard_summary" } });
    check(res, {
      "status is 200": (r) => r.status === 200,
      "has total packages": (r) => r.json("data.total_active_packages") > 0,
      "correct language": (r) => r.json("language") === lang,
    });
  } else {
    // 5% filtered package search
    const url = Math.random() < 0.5
      ? `${BASE_URL}/api/v1/packages?min_price=10000&max_price=40000&page=1&limit=20`
      : `${BASE_URL}/api/v1/packages?is_featured=true&sort_by=price&sort_order=asc&page=1&limit=20`;
    res = http.get(url, { headers, tags: { endpoint: "filtered_packages" } });
    check(res, {
      "status is 200": (r) => r.status === 200,
      "has filtered items": (r) => Array.isArray(r.json("data.items")),
      "correct language": (r) => r.json("language") === lang,
    });
  }

  sleep(0.05);
}
