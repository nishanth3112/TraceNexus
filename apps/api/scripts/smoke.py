"""Smoke test for a deployed API. Stops at the first failed check and exits 1.

Run from the repo root:
    uv run python apps/api/scripts/smoke.py https://api.example.com [--origin https://web.example]
        [--investigate]

The analyst password comes from SMOKE_PASSWORD, or a prompt that doesn't echo it.
--origin checks that the API's CORS allows the web app. --investigate starts one investigation
on an open alert and waits for its report: real model calls, a few cents.
"""

import argparse
import getpass
import os
import sys
import time

import httpx

POLL_SECONDS = 2
RUN_TIMEOUT_SECONDS = 300


def check(ok: bool, label: str, detail: object = "") -> None:
    print(f"{'ok  ' if ok else 'FAIL'} {label} {detail}".rstrip())
    if not ok:
        sys.exit(1)


def investigate(api: httpx.Client) -> None:
    alerts = api.get("/api/alerts", params={"open": "true", "limit": 200}).json()["items"]
    fresh = [a for a in alerts if a["investigation_id"] is None]
    check(bool(fresh), "an open alert without an investigation", f"({len(alerts)} open)")
    started = api.post("/api/investigations", json={"alert_id": fresh[0]["id"]})
    check(started.status_code == 202, "investigation started", started.status_code)
    url = f"/api/investigations/{started.json()['id']}"
    deadline = time.monotonic() + RUN_TIMEOUT_SECONDS
    status = "queued"
    while status in ("queued", "running") and time.monotonic() < deadline:
        time.sleep(POLL_SECONDS)
        status = api.get(f"{url}/events").json()["status"]
    body = api.get(url).json()
    check(status == "awaiting_review", "report ready", body["error"] or status)
    report = body["report"]
    print(f"     {report['recommendation']}, {len(report['claims'])} claims: {report['summary']}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Smoke test for a deployed API.")
    parser.add_argument("url")
    parser.add_argument("--origin", help="the web app's URL, to check CORS")
    parser.add_argument("--investigate", action="store_true")
    args = parser.parse_args()
    password = os.environ.get("SMOKE_PASSWORD") or getpass.getpass("Analyst password: ")

    with httpx.Client(base_url=args.url.rstrip("/"), timeout=30) as api:
        health = api.get("/health")
        check(health.status_code == 200, "/health", health.text)
        login = api.post("/api/auth/login", json={"username": "analyst", "password": password})
        check(login.status_code == 200, "analyst login", login.status_code)
        api.headers["Authorization"] = f"Bearer {login.json()['access_token']}"
        summary = api.get("/api/dashboard/summary")
        check(summary.status_code == 200, "dashboard", summary.json())
        if args.origin:
            preflight = api.options(
                "/api/alerts",
                headers={"Origin": args.origin, "Access-Control-Request-Method": "GET"},
            )
            allowed = preflight.headers.get("access-control-allow-origin")
            check(allowed == args.origin, "CORS allows the web app", allowed)
        if args.investigate:
            investigate(api)


if __name__ == "__main__":
    main()
