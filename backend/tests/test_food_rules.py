import pytest

from app.models import Dish, User
from app.services.food_rules import find_block
from app.vocabulary import normalise_allergens


def dish(name="Test dish", veg_type="veg", jain_friendly=False, allergens=()):
    return Dish(
        name=name, veg_type=veg_type, jain_friendly=jain_friendly, allergens=list(allergens)
    )


def code(dish, diet="nonveg", allergens=()):
    block = find_block(dish, User(diet=diet, allergens=list(allergens)))
    return block.code if block else None


@pytest.mark.parametrize(
    "said, stored",
    [
        (["nuts"], ["peanut", "tree_nut"]),
        (["Tree Nuts", "tree-nut"], ["tree_nut"]),
        (["Peanuts"], ["peanut"]),
        (["lactose"], ["dairy"]),
        (["prawns", "crab"], ["shellfish"]),
        (["wheat"], ["gluten"]),
        (["eggs"], ["egg"]),
        (["Fish"], ["fish"]),
        (["none", ""], []),
        (["mustard"], ["mustard"]),  # unknown words are kept, not dropped
    ],
)
def test_everyday_allergen_words(said, stored):
    assert normalise_allergens(said) == stored


@pytest.mark.parametrize(
    "diet, allowed",
    [
        ("nonveg", {"veg", "jain", "egg", "nonveg"}),
        ("eggetarian", {"veg", "jain", "egg"}),
        ("veg", {"veg", "jain"}),
        ("jain", {"jain"}),
    ],
)
def test_diets(diet, allowed):
    dishes = {
        "veg": dish(),
        "jain": dish(jain_friendly=True),
        "egg": dish(veg_type="egg"),
        "nonveg": dish(veg_type="nonveg"),
    }
    assert {name for name, d in dishes.items() if code(d, diet) is None} == allowed


def test_tagged_allergen_is_blocked():
    assert code(dish(allergens=["peanut"]), allergens=["peanut"]) == "ALLERGEN_BLOCKED"
    assert code(dish(allergens=["dairy"]), allergens=["peanut"]) is None


def test_fish_is_blocked_by_name_because_the_data_has_no_fish_tag():
    fry = dish(name="Fish Fry (Large)", veg_type="nonveg")
    assert code(fry, allergens=["fish"]) == "ALLERGEN_BLOCKED"
    assert code(dish(name="Lemon Rice"), allergens=["fish"]) is None


def test_unknown_allergen_blocks_everything():
    assert code(dish(), allergens=["mustard"]) == "ALLERGEN_UNVERIFIED"
