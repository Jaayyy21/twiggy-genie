"""The one place that decides whether a user may eat a dish."""

from dataclasses import dataclass

from app.models import Cart, Dish, Restaurant, User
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


def rules_for(user: User, cart: Cart | None) -> FoodRules:
    """The profile plus everything said in chat, which is saved on the cart. Allergens are only
    ever added and the strictest diet wins, so nothing said in chat can loosen the profile."""
    if cart is None:
        return FoodRules(diet=user.diet, allergens=sorted(user.allergens))
    return FoodRules(
        diet=strictest_diet(user.diet, cart.stricter_diet),
        allergens=sorted({*user.allergens, *cart.extra_allergens}),
    )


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


def find_place_block(user: User, restaurant: Restaurant) -> Block | None:
    """Why this user may not order from this restaurant at all, or None if they may."""
    name = restaurant.safe_name
    if not restaurant.is_open:
        return Block("RESTAURANT_CLOSED", f"{name} is closed and cannot take orders.")
    if restaurant.city != user.city:
        return Block("OUT_OF_CITY", f"{name} is in {restaurant.city}, but you are in {user.city}.")
    return None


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
