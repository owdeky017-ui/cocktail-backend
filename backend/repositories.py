from __future__ import annotations

from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload


import models
import schemas


class CocktailRepository:
    def __init__(self, db: Session):
        self.db = db

    def list(
        self,
        q: str | None = None,
        category: str | None = None,
        ingredient: str | None = None,
        skip: int = 0,
        limit: int = 50,
    ) -> list[models.Cocktail]:
        query = self.db.query(models.Cocktail)

        if q:
            pattern = f"%{q}%"
            query = query.filter(
                or_(
                    models.Cocktail.name.ilike(pattern),
                    models.Cocktail.items.any(
                        models.RecipeItem.ingredient.has(
                            models.Ingredient.name.ilike(pattern)
                        )
                    ),
                )
            )

        if category:
            query = query.filter(models.Cocktail.category.ilike(category))

        if ingredient:
            query = query.filter(
                models.Cocktail.items.any(
                    models.RecipeItem.ingredient.has(
                        models.Ingredient.name.ilike(f"%{ingredient}%")
                    )
                )
            )

        return query.order_by(models.Cocktail.id).offset(skip).limit(limit).all()

    def list_all_with_ingredients(self) -> list[models.Cocktail]:
        return (
            self.db.query(models.Cocktail)
            .options(joinedload(models.Cocktail.items).joinedload(models.RecipeItem.ingredient))
            .all()
        )

    def get_by_id(self, cocktail_id: int, with_ingredients: bool = False) -> models.Cocktail | None:
        query = self.db.query(models.Cocktail)
        if with_ingredients:
            query = query.options(
                joinedload(models.Cocktail.items).joinedload(models.RecipeItem.ingredient)
            )
        return query.filter(models.Cocktail.id == cocktail_id).first()

    def get_by_name(self, name: str, exclude_id: int | None = None) -> models.Cocktail | None:
        query = self.db.query(models.Cocktail).filter(models.Cocktail.name == name)
        if exclude_id is not None:
            query = query.filter(models.Cocktail.id != exclude_id)
        return query.first()

    def create(self, payload: schemas.CocktailCreate) -> models.Cocktail:
        cocktail = models.Cocktail(**payload.model_dump(exclude={"items"}))
        for item in payload.items:
            cocktail.items.append(
                models.RecipeItem(
                    quantity=item.quantity,
                    unit=item.unit,
                    ingredient_id=item.ingredient_id,
                )
            )
        self.db.add(cocktail)
        self.db.commit()
        self.db.refresh(cocktail)
        return cocktail

    def update(self, cocktail: models.Cocktail, payload: schemas.CocktailCreate) -> models.Cocktail:
        cocktail.name = payload.name
        cocktail.instructions = payload.instructions
        cocktail.glass = payload.glass
        cocktail.category = payload.category
        cocktail.image_url = payload.image_url
        cocktail.items.clear()
        for item in payload.items:
            cocktail.items.append(
                models.RecipeItem(
                    quantity=item.quantity,
                    unit=item.unit,
                    ingredient_id=item.ingredient_id,
                )
            )
        self.db.commit()
        self.db.refresh(cocktail)
        return cocktail

    def delete(self, cocktail: models.Cocktail) -> None:
        self.db.delete(cocktail)
        self.db.commit()


class IngredientRepository:
    def __init__(self, db: Session):
        self.db = db

    def list(
        self,
        kind: schemas.IngredientKind | None = None,
        q: str | None = None,
    ) -> list[models.Ingredient]:
        query = self.db.query(models.Ingredient)
        if kind:
            query = query.filter(models.Ingredient.kind == kind)
        if q:
            query = query.filter(models.Ingredient.name.ilike(f"%{q}%"))
        return query.order_by(models.Ingredient.name).all()

    def get_by_id(self, ingredient_id: int) -> models.Ingredient | None:
        return self.db.query(models.Ingredient).filter(models.Ingredient.id == ingredient_id).first()

    def get_by_name(self, name: str, exclude_id: int | None = None) -> models.Ingredient | None:
        query = self.db.query(models.Ingredient).filter(models.Ingredient.name == name)
        if exclude_id is not None:
            query = query.filter(models.Ingredient.id != exclude_id)
        return query.first()

    def find_missing_ids(self, ingredient_ids: list[int]) -> set[int]:
        if not ingredient_ids:
            return set()
        existing = (
            self.db.query(models.Ingredient.id)
            .filter(models.Ingredient.id.in_(ingredient_ids))
            .all()
        )
        existing_ids = {row_id for (row_id,) in existing}
        return set(ingredient_ids) - existing_ids

    def count_recipe_usage(self, ingredient_id: int) -> int:
        return (
            self.db.query(models.RecipeItem)
            .filter(models.RecipeItem.ingredient_id == ingredient_id)
            .count()
        )

    def create(self, payload: schemas.IngredientCreate) -> models.Ingredient:
        ingredient = models.Ingredient(**payload.model_dump())
        self.db.add(ingredient)
        self.db.commit()
        self.db.refresh(ingredient)
        return ingredient

    def update(
        self,
        ingredient: models.Ingredient,
        payload: schemas.IngredientCreate,
    ) -> models.Ingredient:
        for key, value in payload.model_dump().items():
            setattr(ingredient, key, value)
        self.db.commit()
        self.db.refresh(ingredient)
        return ingredient

    def delete(self, ingredient: models.Ingredient) -> None:
        self.db.delete(ingredient)
        self.db.commit()
