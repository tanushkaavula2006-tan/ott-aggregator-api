"""Catalog domain: Title (movie/show), Genre and Platform with M2M links."""

import enum

from sqlalchemy import (
    CheckConstraint,
    Column,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.models.base import Base, TimestampMixin


class ContentType(str, enum.Enum):
    MOVIE = "movie"
    SHOW = "show"


title_genres = Table(
    "title_genres",
    Base.metadata,
    Column("title_id", ForeignKey("titles.id", ondelete="CASCADE"), primary_key=True),
    Column("genre_id", ForeignKey("genres.id", ondelete="CASCADE"), primary_key=True, index=True),
)

title_platforms = Table(
    "title_platforms",
    Base.metadata,
    Column("title_id", ForeignKey("titles.id", ondelete="CASCADE"), primary_key=True),
    Column(
        "platform_id", ForeignKey("platforms.id", ondelete="CASCADE"), primary_key=True, index=True
    ),
)


class Genre(Base):
    __tablename__ = "genres"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(50), unique=True)
    slug: Mapped[str] = mapped_column(String(60), unique=True, index=True)

    titles: Mapped[list["Title"]] = relationship(
        secondary=title_genres, back_populates="genres", lazy="raise", passive_deletes=True
    )


class Platform(Base):
    __tablename__ = "platforms"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    slug: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    website_url: Mapped[str | None] = mapped_column(String(255))

    titles: Mapped[list["Title"]] = relationship(
        secondary=title_platforms, back_populates="platforms", lazy="raise", passive_deletes=True
    )


class Title(TimestampMixin, Base):
    __tablename__ = "titles"
    __table_args__ = (
        UniqueConstraint("source_platform_id", "external_id", name="uq_titles_source_external"),
        CheckConstraint("rating IS NULL OR (rating >= 0 AND rating <= 10)", name="rating_range"),
        CheckConstraint("release_year >= 1888", name="release_year_min"),
        Index("ix_titles_type_year", "content_type", "release_year"),
        Index("ix_titles_popularity", "popularity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True)
    content_type: Mapped[ContentType] = mapped_column(
        Enum(ContentType, name="content_type", values_callable=lambda e: [m.value for m in e])
    )
    description: Mapped[str | None] = mapped_column(Text)
    release_year: Mapped[int] = mapped_column(Integer, index=True)
    rating: Mapped[float | None] = mapped_column(Float)
    popularity: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    runtime_minutes: Mapped[int | None] = mapped_column(Integer)
    seasons: Mapped[int | None] = mapped_column(Integer)

    # Provenance for titles imported by the background sync (dedupe key).
    external_id: Mapped[str | None] = mapped_column(String(100))
    source_platform_id: Mapped[int | None] = mapped_column(
        ForeignKey("platforms.id", ondelete="SET NULL")
    )

    genres: Mapped[list[Genre]] = relationship(
        secondary=title_genres,
        back_populates="titles",
        lazy="raise",
        passive_deletes=True,
        order_by=Genre.name,
    )
    platforms: Mapped[list[Platform]] = relationship(
        secondary=title_platforms,
        back_populates="titles",
        lazy="raise",
        passive_deletes=True,
        order_by=Platform.name,
    )

    def __repr__(self) -> str:
        return f"<Title id={self.id} name={self.name!r} ({self.release_year})>"
