from sqlalchemy import Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Rating(Base):
    __tablename__ = "ratings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    brew_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("brews.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    overall_score: Mapped[float] = mapped_column(Float, nullable=False)  # execution score
    taste_score: Mapped[float | None] = mapped_column(Float, nullable=True)  # enjoyment, optional
    bitterness: Mapped[float | None] = mapped_column(Float, nullable=True)
    acidity: Mapped[float | None] = mapped_column(Float, nullable=True)
    sweetness: Mapped[float | None] = mapped_column(Float, nullable=True)
    body: Mapped[float | None] = mapped_column(Float, nullable=True)
    aroma: Mapped[float | None] = mapped_column(Float, nullable=True)
    aftertaste: Mapped[float | None] = mapped_column(Float, nullable=True)
    flavor_notes_experienced: Mapped[str | None] = mapped_column(Text, nullable=True)
    flavor_notes_accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    comments: Mapped[str | None] = mapped_column(Text, nullable=True)
    # S-E verdict on this cup. Choosing one also puts the coffee in that tier on the
    # tier board (rating_service._follow_on_board).
    tier: Mapped[str | None] = mapped_column(String(2), nullable=True)

    brew: Mapped["Brew"] = relationship("Brew", back_populates="rating")
