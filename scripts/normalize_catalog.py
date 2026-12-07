import argparse
import httpx

from seed_cocktaildb import guess_kind, map_category


DUPLICATE_INGREDIENT_MAP = {
    "syrup": ("Simple Syrup", "syrup"),
    "sugar syrup": ("Simple Syrup", "syrup"),
    "powdered sugar": ("Sugar", "syrup"),
    "lime": ("Lime juice", "juice"),
}


def merge_duplicate_items(items: list[dict]) -> list[dict]:
    merged: list[dict] = []
    index: dict[tuple[int, str], int] = {}
    for item in items:
        key = (item["ingredient_id"], item["unit"])
        if key in index:
            merged[index[key]]["quantity"] = round(
                merged[index[key]]["quantity"] + item["quantity"], 2
            )
        else:
            index[key] = len(merged)
            merged.append(dict(item))
    return merged


def normalize_catalog(api_url: str) -> None:
    base_url = api_url.rstrip("/")
    with httpx.Client(timeout=60.0) as client:
        client.get(f"{base_url}/health").raise_for_status()

        ingredients = client.get(f"{base_url}/ingredients").json()
        by_lower = {item["name"].strip().lower(): item for item in ingredients}

        remap_ids: dict[int, int] = {}
        for dup_key, (target_name, target_kind) in DUPLICATE_INGREDIENT_MAP.items():
            dup_item = by_lower.get(dup_key)
            if not dup_item:
                continue
            target_key = target_name.lower()
            target_item = by_lower.get(target_key)
            if not target_item:
                resp = client.post(
                    f"{base_url}/ingredients",
                    json={"name": target_name, "kind": target_kind},
                )
                resp.raise_for_status()
                target_item = resp.json()
                by_lower[target_key] = target_item
                print(f"Created canonical ingredient: {target_name}")
            if dup_item["id"] != target_item["id"]:
                remap_ids[dup_item["id"]] = target_item["id"]

        cocktails = client.get(f"{base_url}/cocktails", params={"limit": 100}).json()
        updated_cocktails = 0
        for cocktail in cocktails:
            new_category = map_category(cocktail["name"], cocktail.get("category"))
            raw_items = [
                {
                    "ingredient_id": remap_ids.get(
                        item["ingredient"]["id"], item["ingredient"]["id"]
                    ),
                    "quantity": item["quantity"],
                    "unit": item["unit"],
                }
                for item in cocktail.get("items", [])
            ]
            new_items = merge_duplicate_items(raw_items)
            orig_items = [
                {
                    "ingredient_id": item["ingredient"]["id"],
                    "quantity": item["quantity"],
                    "unit": item["unit"],
                }
                for item in cocktail.get("items", [])
            ]
            if new_category != cocktail.get("category") or new_items != orig_items:
                payload = {
                    "name": cocktail["name"],
                    "instructions": cocktail["instructions"],
                    "glass": cocktail.get("glass"),
                    "category": new_category,
                    "image_url": cocktail.get("image_url"),
                    "items": new_items,
                }
                resp = client.put(f"{base_url}/cocktails/{cocktail['id']}", json=payload)
                resp.raise_for_status()
                updated_cocktails += 1
                print(f"Updated cocktail: {cocktail['name']} -> {new_category}")

        deleted_dups = 0
        for old_id in remap_ids:
            resp = client.delete(f"{base_url}/ingredients/{old_id}")
            resp.raise_for_status()
            deleted_dups += 1
            print(f"Deleted duplicate ingredient ID: {old_id}")

        refreshed = client.get(f"{base_url}/ingredients").json()
        updated_kinds = 0
        for ing in refreshed:
            expected_kind = guess_kind(ing["name"])
            if ing["kind"] != expected_kind:
                resp = client.put(
                    f"{base_url}/ingredients/{ing['id']}",
                    json={"name": ing["name"], "kind": expected_kind},
                )
                resp.raise_for_status()
                updated_kinds += 1
                print(f"Reclassified: {ing['name']} ({ing['kind']} -> {expected_kind})")

        print(
            f"Done on {base_url}: "
            f"{updated_cocktails} cocktails updated, "
            f"{deleted_dups} duplicate sugars removed, "
            f"{updated_kinds} ingredient kinds fixed."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description="Normalize ingredients and cocktail categories.")
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="Target Cocktail App backend URL",
    )
    args = parser.parse_args()
    normalize_catalog(args.api_url)


if __name__ == "__main__":
    main()
