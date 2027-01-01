from datetime import date
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    field_validator,
    model_validator,
)

Rarity = Literal["bronze", "silver", "gold", "platinum"]
Status = Literal["locked", "in_progress", "unlocked"]
Icon = Literal["star", "peak", "music", "compass", "heart", "bolt", "cup", "moon"]
Name = Annotated[str, Field(min_length=1, max_length=100)]
Text = Annotated[str, Field(max_length=2000)]
Number = Annotated[int, Field(ge=0, le=1_000_000_000, strict=True)]
Key = Annotated[str, Field(min_length=8, max_length=128)]
Secret = Annotated[str, Field(min_length=12, max_length=256)]
Login = Annotated[str, Field(pattern=r"^[a-zA-Z0-9._+@-]{3,100}$")]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Profile(Input):
    display_name: Name
    timezone: Name = "Europe/Rome"
    language: Literal["it"] = "it"

    @field_validator("timezone")
    @classmethod
    def zone(cls, v):
        try:
            ZoneInfo(v)
        except (ValueError, ZoneInfoNotFoundError):
            raise ValueError("Fuso orario non valido")
        return v


class SignIn(BaseModel, extra="forbid"):
    login: Login
    password: Secret


class Account(SignIn):
    display_name: Name


class Setup(Account):
    setup_key: Secret


class Password(BaseModel, extra="forbid"):
    password: Secret
    new_password: Secret


class Delete(BaseModel, extra="forbid"):
    password: Secret
    confirmation: Literal["ELIMINA"]


class Token(Input):
    name: Name
    scope: Literal["read", "write"] = "read"
    days: int = Field(default=30, ge=1, le=365)


class CollectionData(Input):
    name: Name
    season: Annotated[str, Field(max_length=64)] | None = None
    icon: Icon = "compass"
    description: Text = ""


class CollectionPatch(Input):
    name: Name | None = None
    season: Annotated[str, Field(max_length=64)] | None = None
    icon: Icon | None = None
    description: Text | None = None
    archived: bool | None = None


class Goal(Input):
    title: Name
    description: Text = ""
    criterion: Annotated[str, Field(min_length=1, max_length=500)]
    rarity: Rarity
    type: Literal["manual", "count"] = "manual"
    target: Number | None = None
    hidden: bool = False
    required_for_platinum: bool = True
    icon: Icon = "star"

    @model_validator(mode="after")
    def consistent(self):
        if self.type == "count" and (not self.target or self.rarity == "platinum"):
            raise ValueError(
                "Il conteggio richiede un obiettivo positivo e non è disponibile per il platino"
            )
        if self.type == "manual" and self.target is not None:
            raise ValueError("I trofei manuali non hanno un obiettivo numerico")
        return self


class NewTrophy(Goal):
    collection_id: Name | None = Field(
        default=None, description="Se omesso, usa la collezione predefinita dell’account."
    )


class Trophy(Goal):
    collection_id: Name


class TrophyPatch(Input):
    title: Name | None = None
    description: Text | None = None
    criterion: Annotated[str, Field(min_length=1, max_length=500)] | None = None
    rarity: Rarity | None = None
    target: Number | None = None
    hidden: bool | None = None
    required_for_platinum: bool | None = None
    icon: Icon | None = None
    archived: bool | None = None


class Record(Input):
    idempotency_key: Key
    occurred_on: date | None = None
    note: Text = ""
    evidence_url: HttpUrl | None = None


class Progress(Record):
    delta: Number | None = None
    value: Number | None = None

    @model_validator(mode="after")
    def operation(self):
        if (self.delta is None) == (self.value is None) or self.delta == 0:
            raise ValueError("Indica solo delta positivo oppure value")
        return self


class Unlock(Record):
    confirmed: Literal[True]


class Correction(Record):
    value: Number
    note: Annotated[str, Field(min_length=1, max_length=2000)]
    confirmed: Literal[True]


class Page(Input):
    offset: int = Field(default=0, ge=0, le=100000000)
    limit: int = Field(default=50, ge=1, le=100)


class CollectionsFilter(Page):
    season: Name | None = None
    archived: bool = False


class Filters(CollectionsFilter):
    collection_id: Name | None = None
    rarity: Rarity | None = None
    status: Status | None = None
    q: Name | None = None
    year: int | None = Field(default=None, ge=1, le=9999)


class HistoryFilter(Page):
    achievement_id: Name | None = None
    unlocks_only: bool = False


class ProfileView(Profile):
    id: str
    login: str
    admin: bool


class Summary(Input):
    total: int
    unlocked: int
    required: int
    completed: int


class Stats(Summary):
    rarities: dict[Rarity, int]
    seasons: dict[str, Summary]


class CollectionView(Summary, CollectionData):
    is_default: bool
    id: str
    archived_at: AwareDatetime | None
    platinum: Status | None


class TrophyView(Trophy):
    id: str
    masked: bool
    progress: int
    status: Status
    archived_at: AwareDatetime | None
    unlocked_at: AwareDatetime | None
    achieved_on: date | None


class EventView(Input):
    id: str
    achievement_id: str
    title: str
    rarity: Rarity
    icon: Icon
    event_type: Literal["unlock", "progress", "correction", "platinum"]
    value: int
    created_at: AwareDatetime
    occurred_on: date
    source: Literal["web", "api", "mcp"]
    note: Text
    evidence_url: HttpUrl | None


class Results[T](Page):
    total: int
    items: list[T]
