from typing import get_args

from sqlalchemy.orm import Session

from app.models.brew import Brew
from app.models.rating import Rating
from app.schemas.rating import RatingCreate, RatingTier, RatingUpdate
from app.services import tier_service

# S-E, best first — what the rating form offers.
TIERS = list(get_args(RatingTier))

# The six taste attributes are recorded as Low / Neutral / High rather than a
# fine-grained scale. They keep their numeric column (1 / 3 / 5) so trends,
# correlations and the recommendation rules ("bitterness >= 4", "body <= 2")
# keep working, and so ratings taken on the old 1-5 slider still read back.
ATTRIBUTES = ["bitterness", "acidity", "sweetness", "body", "aroma", "aftertaste"]
LEVELS = [("low", "Low", 1.0), ("neutral", "Neutral", 3.0), ("high", "High", 5.0)]


def level_of(value: float | None) -> str | None:
    """Bucket a stored attribute value into 'low' / 'neutral' / 'high'."""
    if value is None:
        return None
    if value <= 2.5:
        return "low"
    if value >= 4:
        return "high"
    return "neutral"


def level_label(value: float | None) -> str:
    """Human label for a stored attribute value ('—' when unrated)."""
    bucket = level_of(value)
    return next((label for key, label, _ in LEVELS if key == bucket), "—")


def _follow_on_board(db: Session, brew_id: int, tier: str | None, previous: str | None) -> None:
    """Put the brew's coffee in the tier this tasting gave it.

    Only when the tier was just chosen or changed: re-saving a rating to fix a comment
    mustn't yank a coffee back from where it was since dragged on the board. Clearing
    the tier leaves the board alone — taking a coffee off it is the board's job.
    """
    if not tier or tier == previous:
        return
    brew = db.query(Brew).filter(Brew.id == brew_id).first()
    if brew:
        tier_service.place_from_tasting(db, brew.bean_name, tier)


def create_rating(db: Session, brew_id: int, data: RatingCreate) -> Rating:
    rating = Rating(brew_id=brew_id, **data.model_dump())
    db.add(rating)
    db.commit()
    db.refresh(rating)
    _follow_on_board(db, brew_id, rating.tier, None)
    return rating


def get_rating(db: Session, brew_id: int) -> Rating | None:
    return db.query(Rating).filter(Rating.brew_id == brew_id).first()


def update_rating(db: Session, brew_id: int, data: RatingUpdate) -> Rating | None:
    rating = db.query(Rating).filter(Rating.brew_id == brew_id).first()
    if not rating:
        return None
    previous_tier = rating.tier
    for key, value in data.model_dump(exclude_unset=True).items():
        setattr(rating, key, value)
    db.commit()
    db.refresh(rating)
    _follow_on_board(db, brew_id, rating.tier, previous_tier)
    return rating


def delete_rating(db: Session, brew_id: int) -> bool:
    rating = db.query(Rating).filter(Rating.brew_id == brew_id).first()
    if not rating:
        return False
    db.delete(rating)
    db.commit()
    return True
