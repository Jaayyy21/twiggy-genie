"""The one place that decides whether a user may eat a dish."""

from dataclasses import dataclass

from app.models import Cart, Dish, User
from app.vocabulary import (
    DIETS_BY_STRICTNESS,
    NAME_CHECKED_ALLERGENS,
    TAGGED_ALLERGENS,
    VERIFIABLE_ALLERGENS,
)


@dataclass(frozen=True)
class FoodRules:
    diet: str
    allergens: list[str]


@dataclass(frozen=True)
class Block:
    code: str
    reason: str


def strictest_diet(*diets: str | None) -> str:
    return max((diet for diet in diets if diet), key=DIETS_BY_STRICTNESS.index)


def rules_for(
    user: User,
    cart: Cart | None,
    extra_allergens: list[str] | None = None,
    stricter_diet: str | None = None,
) -> FoodRules:
    """The profile plus everything said in chat. Allergens are only ever added and the
    strictest diet wins, so nothing said in chat can loosen the profile."""
    allergens = {*user.allergens, *(extra_allergens or [])}
    diets = [user.diet, stricter_diet]
    if cart:
        allergens.update(cart.extra_allergens)
        diets.append(cart.stricter_diet)
    return FoodRules(diet=strictest_diet(*diets), allergens=sorted(allergens))


def unverified_allergens(allergens: list[str]) -> list[str]:
    return [allergen for allergen in allergens if allergen not in VERIFIABLE_ALLERGENS]


def fits_diet(dish: Dish, diet: str) -> bool:
    match diet:
        case "nonveg":
            return True
        case "eggetarian":
            return dish.veg_type in ("veg", "egg")
        case "veg":
            return dish.veg_type == "veg"
        case "jain":
            return dish.veg_type == "veg" and dish.jain_friendly
    raise ValueError(f"Unknown diet: {diet}")


def contains_allergen(dish: Dish, allergen: str) -> bool:
    if allergen in TAGGED_ALLERGENS:
        return allergen in dish.allergens
    return any(word in dish.name.lower() for word in NAME_CHECKED_ALLERGENS[allergen])


def find_block(dish: Dish, rules: FoodRules) -> Block | None:
    """Why this dish may not be ordered under these rules, or None if it may."""
    unknown = unverified_allergens(rules.allergens)
    if unknown:
        # Fail closed: Twiggy has no data on this allergen, so no dish can be called safe.
        return Block(
            "ALLERGEN_UNVERIFIED",
            f"Twiggy has no data on this allergen and cannot check for it: {', '.join(unknown)}.",
        )
    found = [allergen for allergen in rules.allergens if contains_allergen(dish, allergen)]
    if found:
        return Block("ALLERGEN_BLOCKED", f"{dish.safe_name} is not safe: {', '.join(found)}.")
    if not fits_diet(dish, rules.diet):
        return Block("DIET_BLOCKED", f"{dish.safe_name} does not fit a {rules.diet} diet.")
    return None
