from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

import mixology
import models
import schemas
from database import Base, SessionLocal, engine, get_db
from repositories import CocktailRepository, IngredientRepository


Base.metadata.create_all(bind=engine)


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_data()
    yield


app = FastAPI(title="Cocktail App", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://cocktail-cloud.netlify.app",
    ],
    allow_methods=["*"],
    allow_headers=["*"],
)


def get_cocktail_repo(db: Session = Depends(get_db)) -> CocktailRepository:
    return CocktailRepository(db)


def get_ingredient_repo(db: Session = Depends(get_db)) -> IngredientRepository:
    return IngredientRepository(db)


def seed_data():
    db = SessionLocal()
    try:
        if db.query(models.Cocktail).count() > 0:
            return

        ingredients = {
            "Gin": "base",
            "Vodka": "base",
            "Campari": "liqueur",
            "Sweet Vermouth": "liqueur",
            "Lemon juice": "juice",
            "Simple Syrup": "syrup",
            "Soda water": "mixer",
            "Tonic Water": "mixer",
        }
        for name, kind in ingredients.items():
            db.add(models.Ingredient(name=name, kind=kind))
        db.commit()

        ids = {i.name: i.id for i in db.query(models.Ingredient).all()}

        recipes = [
            (
                "Negroni",
                "Stir with ice and strain into a rocks glass over a large cube.",
                "Rocks",
                "Classic",
                "https://www.thecocktaildb.com/images/media/drink/qgdu971561574065.jpg",
                [("Gin", 30), ("Campari", 30), ("Sweet Vermouth", 30)],
            ),
            (
                "Gin Tonic",
                "Build over ice in a highball glass and stir gently.",
                "Highball",
                "Classic",
                "https://www.thecocktaildb.com/images/media/drink/qcgz0t1643821443.jpg",
                [("Gin", 50), ("Tonic Water", 150)],
            ),
            (
                "Gin Sour",
                "Shake with ice and strain into a chilled coupe.",
                "Coupe",
                "Sour",
                "https://www.thecocktaildb.com/images/media/drink/noxp7e1606769224.jpg",
                [("Gin", 50), ("Lemon juice", 25), ("Simple Syrup", 15)],
            ),
            (
                "Vodka Soda",
                "Build over ice in a highball glass and stir gently.",
                "Highball",
                "Classic",
                "https://www.thecocktaildb.com/images/media/drink/9koz3f1643821062.jpg",
                [("Vodka", 50), ("Soda water", 150)],
            ),
        ]

        for name, instructions, glass, category, image_url, items in recipes:
            cocktail = models.Cocktail(
                name=name,
                instructions=instructions,
                glass=glass,
                category=category,
                image_url=image_url,
            )
            for ingredient_name, quantity in items:
                cocktail.items.append(
                    models.RecipeItem(
                        quantity=quantity,
                        unit="ml",
                        ingredient_id=ids[ingredient_name],
                    )
                )
            db.add(cocktail)

        db.commit()
    finally:
        db.close()


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/cocktails", response_model=list[schemas.Cocktail])
def list_cocktails(
    q: str | None = Query(default=None, min_length=1, max_length=50),
    category: str | None = Query(default=None, min_length=1, max_length=50),
    ingredient: str | None = Query(default=None, min_length=1, max_length=50),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    repo: CocktailRepository = Depends(get_cocktail_repo),
):
    return repo.list(
        q=q,
        category=category,
        ingredient=ingredient,
        skip=skip,
        limit=limit,
    )


@app.get("/cocktails/{cocktail_id}", response_model=schemas.Cocktail)
def get_cocktail(
    cocktail_id: int,
    repo: CocktailRepository = Depends(get_cocktail_repo),
):
    cocktail = repo.get_by_id(cocktail_id)
    if not cocktail:
        raise HTTPException(status_code=404, detail="Cocktail not found")
    return cocktail


@app.post("/cocktails", response_model=schemas.Cocktail, status_code=201)
def create_cocktail(
    payload: schemas.CocktailCreate,
    cocktail_repo: CocktailRepository = Depends(get_cocktail_repo),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repo),
):
    if cocktail_repo.get_by_name(payload.name):
        raise HTTPException(status_code=400, detail="Cocktail with this name already exists")
    ingredient_ids = [item.ingredient_id for item in payload.items]
    missing_ids = ingredient_repo.find_missing_ids(ingredient_ids)
    if missing_ids:
        raise HTTPException(
            status_code=400,
            detail=f"Ingredients with IDs {missing_ids} do not exist",
        )
    return cocktail_repo.create(payload)


@app.put("/cocktails/{cocktail_id}", response_model=schemas.Cocktail)
def update_cocktail(
    cocktail_id: int,
    payload: schemas.CocktailCreate,
    cocktail_repo: CocktailRepository = Depends(get_cocktail_repo),
    ingredient_repo: IngredientRepository = Depends(get_ingredient_repo),
):
    cocktail = cocktail_repo.get_by_id(cocktail_id)
    if not cocktail:
        raise HTTPException(status_code=404, detail="Cocktail not found")
    if cocktail_repo.get_by_name(payload.name, exclude_id=cocktail_id):
        raise HTTPException(status_code=400, detail="Cocktail with this name already exists")
    ingredient_ids = [item.ingredient_id for item in payload.items]
    missing_ids = ingredient_repo.find_missing_ids(ingredient_ids)
    if missing_ids:
        raise HTTPException(
            status_code=400,
            detail=f"Ingredients with IDs {missing_ids} do not exist",
        )
    return cocktail_repo.update(cocktail, payload)


@app.delete("/cocktails/{cocktail_id}", status_code=204)
def delete_cocktail(
    cocktail_id: int,
    repo: CocktailRepository = Depends(get_cocktail_repo),
):
    cocktail = repo.get_by_id(cocktail_id)
    if not cocktail:
        raise HTTPException(status_code=404, detail="Cocktail not found")
    repo.delete(cocktail)
    return None


@app.get("/ingredients", response_model=list[schemas.Ingredient])
def list_ingredients(
    kind: schemas.IngredientKind | None = Query(default=None),
    q: str | None = Query(default=None, min_length=1, max_length=50),
    repo: IngredientRepository = Depends(get_ingredient_repo),
):
    return repo.list(kind=kind, q=q)


@app.get("/ingredients/{ingredient_id}", response_model=schemas.Ingredient)
def get_ingredient(
    ingredient_id: int,
    repo: IngredientRepository = Depends(get_ingredient_repo),
):
    ingredient = repo.get_by_id(ingredient_id)
    if not ingredient:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    return ingredient


@app.post("/ingredients", response_model=schemas.Ingredient, status_code=201)
def create_ingredient(
    payload: schemas.IngredientCreate,
    repo: IngredientRepository = Depends(get_ingredient_repo),
):
    if repo.get_by_name(payload.name):
        raise HTTPException(status_code=400, detail="Ingredient with this name already exists")
    return repo.create(payload)


@app.put("/ingredients/{ingredient_id}", response_model=schemas.Ingredient)
def update_ingredient(
    ingredient_id: int,
    payload: schemas.IngredientCreate,
    repo: IngredientRepository = Depends(get_ingredient_repo),
):
    ingredient = repo.get_by_id(ingredient_id)
    if not ingredient:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    if repo.get_by_name(payload.name, exclude_id=ingredient_id):
        raise HTTPException(status_code=400, detail="Ingredient with this name already exists")
    return repo.update(ingredient, payload)


@app.delete("/ingredients/{ingredient_id}", status_code=204)
def delete_ingredient(
    ingredient_id: int,
    repo: IngredientRepository = Depends(get_ingredient_repo),
):
    ingredient = repo.get_by_id(ingredient_id)
    if not ingredient:
        raise HTTPException(status_code=404, detail="Ingredient not found")
    if repo.count_recipe_usage(ingredient_id) > 0:
        raise HTTPException(status_code=400, detail="Ingredient is still used in recipes")
    repo.delete(ingredient)
    return None


@app.get("/suggest")
def suggest_cocktails(
    available_ingredients: list[str] = Query(..., min_length=1),
    limit: int = Query(default=5, ge=1, le=20),
    repo: CocktailRepository = Depends(get_cocktail_repo),
):
    cocktails = repo.list_all_with_ingredients()
    suggestions = mixology.suggest(
        cocktails=[
            {
                "name": cocktail.name,
                "ingredients": [item.ingredient.name for item in cocktail.items],
            }
            for cocktail in cocktails
        ],
        available_ingredients=available_ingredients,
        limit=limit,
    )
    available_set = {item.strip().lower() for item in available_ingredients}
    by_name = {cocktail.name: cocktail for cocktail in cocktails}
    results = []
    for name, score in suggestions:
        cocktail = by_name[name]
        recipe_names = [item.ingredient.name for item in cocktail.items]
        matched = [ing for ing in recipe_names if ing.strip().lower() in available_set]
        missing = [ing for ing in recipe_names if ing.strip().lower() not in available_set]
        results.append(
            {
                "id": cocktail.id,
                "name": name,
                "score": score,
                "category": cocktail.category,
                "image_url": cocktail.image_url,
                "matched_ingredients": matched,
                "missing_ingredients": missing,
            }
        )
    return results


@app.get("/cocktails/{cocktail_id}/scale")
def scale_cocktail(
    cocktail_id: int,
    servings: float = Query(default=1.0, gt=0, le=50),
    repo: CocktailRepository = Depends(get_cocktail_repo),
):
    cocktail = repo.get_by_id(cocktail_id, with_ingredients=True)
    if not cocktail:
        raise HTTPException(status_code=404, detail="Cocktail not found")
    if not cocktail.items:
        raise HTTPException(status_code=400, detail="Cocktail has no ingredients to scale")

    amounts = [(f"{item.quantity:g} {item.unit}", f"{item.quantity:g} {item.unit}") for item in cocktail.items]
    scaled = mixology.scale(amounts, servings)
    scaled_items = []
    for item, (amount, _) in zip(cocktail.items, scaled):
        quantity, unit = mixology.normalize_unit(amount)
        millilitres = mixology.to_ml(quantity, unit) if unit in mixology.UNIT_TO_ML else None
        scaled_items.append(
            {
                "ingredient": item.ingredient.name,
                "amount": amount,
                "millilitres": round(millilitres, 2) if millilitres is not None else None,
            }
        )
    return {
        "name": cocktail.name,
        "servings": servings,
        "items": scaled_items,
    }
