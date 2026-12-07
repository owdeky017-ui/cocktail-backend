import argparse
import httpx

import mixology


COCKTAILDB_SEARCH_URL = "https://www.thecocktaildb.com/api/json/v1/1/search.php"
ALLOWED_UNITS = {"ml", "oz", "tsp", "tbsp", "dash", "piece"}
TARGET_DRINKS = [
    "Margarita",
    "Mojito",
    "Old Fashioned",
    "Daiquiri",
    "Whiskey Sour",
    "Manhattan",
    "Dry Martini",
    "Moscow Mule",
    "Aperol Spritz",
    "Espresso Martini",
    "Cosmopolitan",
    "Paloma",
    "Long Island Tea",
    "Pina Colada",
    "Mai Tai",
    "Bloody Mary",
    "Sex on the Beach",
    "Tequila Sunrise",
    "Cuba Libre",
    "Dark and Stormy",
    "White Russian",
    "Sidecar",
    "French 75",
    "Blue Lagoon",
]


def guess_kind(name: str) -> str:
    lower = name.lower()
    if any(k in lower for k in ("gin", "vodka", "rum", "tequila", "whiskey", "whisky", "bourbon", "rye", "brandy")):
        return "base"
    if any(k in lower for k in ("vermouth", "liqueur", "triple sec", "cointreau", "campari", "aperol", "kahlua")):
        return "liqueur"
    if "juice" in lower:
        return "juice"
    if any(k in lower for k in ("syrup", "sugar", "grenadine", "honey")):
        return "syrup"
    if "bitter" in lower:
        return "bitter"
    if any(k in lower for k in ("mint", "lime", "lemon", "cherry", "olive", "orange", "twist", "salt", "egg")):
        return "garnish"
    return "other"


def parse_measure(raw: str | None) -> tuple[float, str]:
    if not raw or not raw.strip():
        return 1.0, "piece"
    try:
        quantity, unit = mixology.normalize_unit(raw)
    except ValueError:
        return 1.0, "piece"
    if quantity <= 0 or quantity > 5000 or unit not in ALLOWED_UNITS:
        return 1.0, "piece"
    return round(quantity, 2), unit


def fetch_drink(client: httpx.Client, name: str) -> dict | None:
    response = client.get(COCKTAILDB_SEARCH_URL, params={"s": name})
    response.raise_for_status()
    drinks = response.json().get("drinks") or []
    if not drinks:
        return None
    for drink in drinks:
        if (drink.get("strDrink") or "").strip().lower() == name.lower():
            return drink
    return drinks[0]


def seed_from_cocktaildb(api_url: str) -> None:
    base_url = api_url.rstrip("/")
    with httpx.Client(timeout=60.0) as client:
        health = client.get(f"{base_url}/health")
        health.raise_for_status()

        existing_ingredients = client.get(f"{base_url}/ingredients").json()
        ingredient_ids = {item["name"].strip().lower(): item["id"] for item in existing_ingredients}

        existing_cocktails = client.get(f"{base_url}/cocktails", params={"limit": 100}).json()
        cocktail_names = {item["name"].strip().lower() for item in existing_cocktails}

        created_count = 0
        for target_name in TARGET_DRINKS:
            drink = fetch_drink(client, target_name)
            if not drink:
                print(f"Not found on TheCocktailDB: {target_name}")
                continue

            drink_name = (drink.get("strDrink") or target_name).strip()
            if drink_name.lower() in cocktail_names:
                print(f"Skipped (exists): {drink_name}")
                continue

            items = []
            for idx in range(1, 16):
                raw_ingredient = drink.get(f"strIngredient{idx}")
                if not raw_ingredient or not raw_ingredient.strip():
                    continue
                ing_name = raw_ingredient.strip()
                ing_key = ing_name.lower()
                if ing_key not in ingredient_ids:
                    resp = client.post(
                        f"{base_url}/ingredients",
                        json={"name": ing_name, "kind": guess_kind(ing_name)},
                    )
                    resp.raise_for_status()
                    ingredient_ids[ing_key] = resp.json()["id"]

                quantity, unit = parse_measure(drink.get(f"strMeasure{idx}"))
                items.append({
                    "ingredient_id": ingredient_ids[ing_key],
                    "quantity": quantity,
                    "unit": unit,
                })

            payload = {
                "name": drink_name,
                "instructions": (drink.get("strInstructions") or "Mix and serve.").strip(),
                "glass": (drink.get("strGlass") or "").strip() or None,
                "category": (drink.get("strCategory") or "").strip() or None,
                "image_url": (drink.get("strDrinkThumb") or "").strip() or None,
                "items": items,
            }
            created = client.post(f"{base_url}/cocktails", json=payload)
            created.raise_for_status()
            cocktail_names.add(drink_name.lower())
            created_count += 1
            print(f"Created: {drink_name} ({len(items)} ingredients)")

        print(f"Done. Added {created_count} new cocktails to {base_url}.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed cocktails from TheCocktailDB API.")
    parser.add_argument(
        "--api-url",
        default="http://127.0.0.1:8000",
        help="Target Cocktail App backend URL",
    )
    args = parser.parse_args()
    seed_from_cocktaildb(args.api_url)


if __name__ == "__main__":
    main()
