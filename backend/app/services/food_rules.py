"""The one place that decides whether a user may eat a dish."""

from dataclasses import dataclass

from app.models import Dish, User
from app.vocabulary import NAME_CHECKED_ALLERGENS, TAGGED_ALLERGENS, VERIFIABLE_ALLERGENS


@dataclass(frozen=True)
class Block:
    code: str
    reason: str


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
    return NAME_CHECKED_ALLERGENS[allergen] in dish.name.lower()


def find_block(dish: Dish, user: User) -> Block | None:
    """Why this user may not order this dish, or None if they may."""
    unknown = unverified_allergens(user.allergens)
    if unknown:
        # Fail closed: Twiggy has no data on this allergen, so no dish can be called safe.
        return Block(
            "ALLERGEN_UNVERIFIED",
            f"Twiggy has no data on this allergen and cannot check for it: {', '.join(unknown)}.",
        )
    found = [allergen for allergen in user.allergens if contains_allergen(dish, allergen)]
    if found:
        return Block("ALLERGEN_BLOCKED", f"{dish.name} contains {', '.join(found)}.")
    if not fits_diet(dish, user.diet):
        return Block("DIET_BLOCKED", f"{dish.name} does not fit a {user.diet} diet.")
    return None
