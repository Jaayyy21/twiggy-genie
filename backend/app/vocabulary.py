"""The fixed words Twiggy understands, and how user input is mapped onto them."""

# City centres. Used as the user's coordinates, because Twiggy does not geocode addresses.
CITY_CENTRES = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.0760, 72.8777),
    "Delhi": (28.6139, 77.2090),
    "Hyderabad": (17.3850, 78.4867),
    "Chennai": (13.0827, 80.2707),
    "Pune": (18.5204, 73.8567),
}
CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "new delhi": "Delhi",
    "madras": "Chennai",
}

# Each diet allows only part of what the one before it allows.
DIETS_BY_STRICTNESS = ("nonveg", "eggetarian", "veg", "jain")

# Allergens that the dataset tags on dishes.
TAGGED_ALLERGENS = ("dairy", "gluten", "soy", "peanut", "tree_nut", "egg", "shellfish")
# Allergens the dataset does not tag, found by words in the dish name instead. A fish allergy
# also blocks other seafood, to be safe.
NAME_CHECKED_ALLERGENS = {"fish": ("fish", "prawn", "shrimp", "crab", "lobster")}
VERIFIABLE_ALLERGENS = {*TAGGED_ALLERGENS, *NAME_CHECKED_ALLERGENS}

ALLERGEN_SYNONYMS = {
    "nut": ("peanut", "tree_nut"),
    "groundnut": ("peanut",),
    "moongphali": ("peanut",),
    "treenut": ("tree_nut",),
    "almond": ("tree_nut",),
    "badam": ("tree_nut",),
    "cashew": ("tree_nut",),
    "kaju": ("tree_nut",),
    "pistachio": ("tree_nut",),
    "walnut": ("tree_nut",),
    "hazelnut": ("tree_nut",),
    "milk": ("dairy",),
    "doodh": ("dairy",),
    "dairy_product": ("dairy",),
    "milk_product": ("dairy",),
    "lactose": ("dairy",),
    "cheese": ("dairy",),
    "paneer": ("dairy",),
    "butter": ("dairy",),
    "ghee": ("dairy",),
    "curd": ("dairy",),
    "wheat": ("gluten",),
    "maida": ("gluten",),
    "soya": ("soy",),
    "soybean": ("soy",),
    "anda": ("egg",),
    "shell_fish": ("shellfish",),
    "prawn": ("shellfish",),
    "shrimp": ("shellfish",),
    "crab": ("shellfish",),
    "lobster": ("shellfish",),
    "crustacean": ("shellfish",),
    "seafood": ("shellfish", "fish"),
}
NO_ALLERGEN_WORDS = {
    "", "none", "no", "nil", "na", "n/a", "no_allergy", "no_allergies", "none_known",
}  # fmt: skip


def normalise_city(value: object) -> object:
    if not isinstance(value, str):
        return value
    name = " ".join(value.split()).lower()
    return CITY_ALIASES.get(name, name.title())


def normalise_diet(value: object) -> object:
    if not isinstance(value, str):
        return value
    word = value.strip().lower().replace("-", "").replace(" ", "").replace("_", "")
    return "veg" if word == "vegetarian" else word


def normalise_allergens(values: list[str]) -> list[str]:
    """Map everyday words to known allergens. Unknown words are kept, never dropped:
    food_rules blocks ordering while one of them is on the profile."""
    result: set[str] = set()
    for value in (part for text in values for part in text.split(",")):
        word = "_".join(value.lower().replace("-", " ").replace("_", " ").split())
        singular = word.removesuffix("s")
        if word in NO_ALLERGEN_WORDS:
            continue
        for candidate in (word, singular):
            if candidate in VERIFIABLE_ALLERGENS:
                result.add(candidate)
                break
            if candidate in ALLERGEN_SYNONYMS:
                result.update(ALLERGEN_SYNONYMS[candidate])
                break
        else:
            result.add(word)
    return sorted(result)
