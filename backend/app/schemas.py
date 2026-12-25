"""Input and output shapes shared by every caller of the services."""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, EmailStr, Field

from app.vocabulary import normalise_allergens, normalise_city, normalise_diet

City = Annotated[
    Literal["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"],
    BeforeValidator(normalise_city),
]
Diet = Annotated[
    Literal["veg", "eggetarian", "jain", "nonveg"],
    BeforeValidator(normalise_diet),
]
Allergens = Annotated[
    list[Annotated[str, Field(max_length=40)]],
    Field(max_length=20),
    AfterValidator(normalise_allergens),
]
Budget = Annotated[int, Field(gt=0, le=1_000_000)]
Name = Annotated[str, Field(min_length=1, max_length=80)]
Address = Annotated[str, Field(min_length=5, max_length=300)]
OrderStatus = Literal[
    "PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED", "CANCELLED"
]


class Input(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)


# --- accounts ---


class SignupIn(Input):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    name: Name
    city: City
    address: Address | None = None
    diet: Diet
    allergens: Allergens = []
    default_budget: Budget | None = None


class LoginIn(Input):
    email: EmailStr
    password: str = Field(max_length=128)


class ProfilePatch(Input):
    name: Name | None = None
    city: City | None = None
    address: Address | None = None
    diet: Diet | None = None
    allergens: Allergens | None = None
    default_budget: Budget | None = None


class EvalProfileIn(Input):
    diet: Diet
    allergens: Allergens | None = None
    city: City = "Bengaluru"
    budget: Budget | None = None


class ProfileOut(BaseModel):
    email: str
    name: str
    city: str
    address: str
    diet: str
    allergens: list[str]
    unverified_allergens: list[str]
    default_budget: int | None


class TokenOut(BaseModel):
    token: str


class TokenCreateIn(Input):
    label: str = Field(default="MCP client", min_length=1, max_length=60)


class CreatedTokenOut(TokenOut):
    """The only response that ever contains the raw token."""

    id: uuid.UUID
    label: str
    expires_at: datetime


class TokenInfo(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    label: str
    created_at: datetime
    expires_at: datetime
    revoked_at: datetime | None


class FoodExtras(Input):
    """Limits said in chat, such as "no peanuts today". They can only tighten the profile."""

    extra_allergens: Allergens = []
    stricter_diet: Diet | None = None


# --- catalogue ---


class SearchFilters(FoodExtras):
    query: str | None = Field(default=None, max_length=100)
    city: City | None = None
    cuisine: str | None = Field(default=None, max_length=40)
    max_price: Budget | None = None
    min_rating: float | None = Field(default=None, ge=0, le=5)
    min_spice: int | None = Field(default=None, ge=0, le=5)
    max_spice: int | None = Field(default=None, ge=0, le=5)
    max_eta_minutes: int | None = Field(default=None, gt=0)
    open_only: bool = True
    limit: int = Field(default=5, ge=1, le=20)
    offset: int = Field(default=0, ge=0)


class DishOut(BaseModel):
    dish_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float


class SearchDish(DishOut):
    eta_minutes: int | None


class MenuDish(SearchDish):
    allowed: bool
    blocked_reason: str | None


class RestaurantOut(BaseModel):
    restaurant_id: str
    name: str
    summary: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    is_open: bool
    open_hours: str
    in_your_city: bool
    travel_minutes: int | None


class RestaurantMatch(RestaurantOut):
    dishes: list[SearchDish]
    total_matching_dishes: int


class SimilarRestaurant(BaseModel):
    restaurant_id: str
    name: str
    cuisine: str


class SearchOut(BaseModel):
    city: str
    max_price: int | None
    restaurants: list[RestaurantMatch]
    total_restaurants: int
    similar_names: list[SimilarRestaurant]
    hidden_dishes: dict[str, int]
    # The query names food Twiggy sells, but none in this city that this user may eat.
    unavailable_here: bool
    cuisines_in_city: list[str]
    unverified_allergens: list[str]


class RestaurantPageOut(RestaurantOut):
    """For people reading the website only. No MCP tool returns the description, because it is
    untrusted text that a model could mistake for instructions."""

    description: str


class MenuOut(BaseModel):
    restaurant: RestaurantOut
    dishes: list[MenuDish]


# --- cart ---


class AddItemIn(FoodExtras):
    dish_id: str
    quantity: int = 1
    replace_cart: bool = False


class SetQuantityIn(FoodExtras):
    quantity: int


class CartLine(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int
    allowed: bool
    blocked_reason: str | None


class CartOut(BaseModel):
    restaurant: RestaurantOut | None
    items: list[CartLine]
    total: int
    eta_minutes: int | None
    default_budget: int | None
    over_budget_by: int
    delivery_address: str
    extra_allergens: list[str]
    stricter_diet: str | None
    warnings: list[str]
    version: int


# --- checkout ---


class PreviewOut(CartOut):
    confirmation_id: str
    expires_at: datetime
    requires_reconfirmation: bool
    message: str


class PlaceOrderIn(Input):
    confirmation_id: str


# --- orders ---


class OrderEventOut(BaseModel):
    status: OrderStatus
    at: datetime


class OrderLine(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int


class OrderOut(BaseModel):
    order_id: uuid.UUID
    status: OrderStatus
    can_cancel: bool
    restaurant_id: str
    restaurant_name: str
    delivery_address: str
    total: int
    eta_minutes: int
    items: list[OrderLine]
    timeline: list[OrderEventOut]


class UsualDish(BaseModel):
    """A dish from past orders, checked against today's profile, menu and opening."""

    dish_id: str
    name: str
    restaurant_name: str
    price: int
    times_ordered: int
    blocked_reason: str | None


# --- chat ---


class ChatIn(Input):
    message: str = Field(default="", max_length=1000)
    session_id: uuid.UUID | None = None
    # Set by the Confirm button. The same as saying yes to that one preview.
    confirm_id: str | None = Field(default=None, max_length=100)


class ChatMessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    role: str
    content: str
    tool_trace: list[dict] | None
