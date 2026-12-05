from typing import Literal

from pydantic import BaseModel, Field

# The tiers a tasting can give: the tier board's letters bar F, which stays a
# board-only placement.
RatingTier = Literal["S", "A", "B", "C", "D", "E"]


class RatingBase(BaseModel):
    overall_score: float = Field(ge=1, le=10)  # execution
    taste_score: float | None = Field(default=None, ge=1, le=10)  # enjoyment, optional
    bitterness: float | None = Field(default=None, ge=1, le=5)
    acidity: float | None = Field(default=None, ge=1, le=5)
    sweetness: float | None = Field(default=None, ge=1, le=5)
    body: float | None = Field(default=None, ge=1, le=5)
    aroma: float | None = Field(default=None, ge=1, le=5)
    aftertaste: float | None = Field(default=None, ge=1, le=5)
    flavor_notes_experienced: str | None = None
    flavor_notes_accuracy: float | None = None
    comments: str | None = None
    tier: RatingTier | None = None


class RatingCreate(RatingBase):
    pass


class RatingUpdate(BaseModel):
    overall_score: float | None = Field(default=None, ge=1, le=10)
    taste_score: float | None = Field(default=None, ge=1, le=10)
    bitterness: float | None = Field(default=None, ge=1, le=5)
    acidity: float | None = Field(default=None, ge=1, le=5)
    sweetness: float | None = Field(default=None, ge=1, le=5)
    body: float | None = Field(default=None, ge=1, le=5)
    aroma: float | None = Field(default=None, ge=1, le=5)
    aftertaste: float | None = Field(default=None, ge=1, le=5)
    flavor_notes_experienced: str | None = None
    flavor_notes_accuracy: float | None = None
    comments: str | None = None
    tier: RatingTier | None = None


class RatingRead(RatingBase):
    id: int
    brew_id: int

    model_config = {"from_attributes": True}
