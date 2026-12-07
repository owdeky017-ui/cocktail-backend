import argparse
import sys
import time
import httpx


DEFAULT_ORIGIN = "https://cocktail-cloud.netlify.app"


def wait_for_health(client: httpx.Client, base_url: str, retries: int = 5) -> None:
    last_error = None
    for attempt in range(1, retries + 1):
        try:
            response = client.get(f"{base_url}/health")
            if response.status_code == 200 and response.json() == {"status": "ok"}:
                print(f"[PASS] GET /health (attempt {attempt})")
                return
            last_error = f"Unexpected response: {response.status_code} {response.text}"
        except httpx.HTTPError as exc:
            last_error = str(exc)
        if attempt < retries:
            time.sleep(5)
    raise AssertionError(f"Health check failed after {retries} attempts: {last_error}")


def run_smoke_checks(base_url: str, origin: str) -> None:
    base_url = base_url.rstrip("/")
    with httpx.Client(timeout=60.0) as client:
        wait_for_health(client, base_url)

        start = time.perf_counter()
        cocktails_resp = client.get(f"{base_url}/cocktails")
        elapsed_ms = (time.perf_counter() - start) * 1000
        assert cocktails_resp.status_code == 200, f"GET /cocktails -> {cocktails_resp.status_code}"
        cocktails = cocktails_resp.json()
        assert len(cocktails) > 0, "GET /cocktails returned an empty list"
        print(f"[PASS] GET /cocktails ({len(cocktails)} items, {elapsed_ms:.0f} ms)")

        ingredients_resp = client.get(f"{base_url}/ingredients")
        assert ingredients_resp.status_code == 200, f"GET /ingredients -> {ingredients_resp.status_code}"
        ingredients = ingredients_resp.json()
        assert len(ingredients) > 0, "GET /ingredients returned an empty list"
        print(f"[PASS] GET /ingredients ({len(ingredients)} items)")

        suggest_resp = client.get(
            f"{base_url}/suggest",
            params={"available_ingredients": ["Gin", "Campari"]},
        )
        assert suggest_resp.status_code == 200, f"GET /suggest -> {suggest_resp.status_code}"
        suggestions = suggest_resp.json()
        assert len(suggestions) > 0, "GET /suggest returned an empty list"
        print(f"[PASS] GET /suggest (top match: {suggestions[0]['name']} {suggestions[0]['score']})")

        first_id = cocktails[0]["id"]
        scale_resp = client.get(f"{base_url}/cocktails/{first_id}/scale", params={"servings": 2})
        assert scale_resp.status_code == 200, f"GET /cocktails/{first_id}/scale -> {scale_resp.status_code}"
        scaled = scale_resp.json()
        assert len(scaled.get("items", [])) > 0, "Scale returned no items"
        print(f"[PASS] GET /cocktails/{first_id}/scale?servings=2 ({len(scaled['items'])} items)")

        cors_resp = client.options(
            f"{base_url}/cocktails",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        allow_origin = cors_resp.headers.get("access-control-allow-origin")
        assert allow_origin == origin, f"CORS mismatch: expected {origin}, got {allow_origin}"
        print(f"[PASS] CORS preflight allows {origin}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run read-only smoke checks against a live backend.")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Target backend base URL")
    parser.add_argument("--origin", default=DEFAULT_ORIGIN, help="Frontend origin to verify in CORS")
    args = parser.parse_args()

    try:
        run_smoke_checks(args.url, args.origin)
    except Exception as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        sys.exit(1)
    print("All 6 smoke checks passed.")


if __name__ == "__main__":
    main()
