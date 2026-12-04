from __future__ import annotations

from datetime import UTC, datetime, timedelta
from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship
from database import Base

class Links(Base):
    __tablename__ = "links"

    link_id : Mapped[int] = mapped_column(Integer, primary_key=True, index= True)
    shortcode : Mapped[str] = mapped_column(String(10), unique=True, nullable=False, index=True)
    custom_alias : Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True )
    long_url : Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    creation_date : Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda : datetime.now(UTC)
    )
    expiration_date : Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default= lambda : datetime.now(UTC) + timedelta(days=10)
    )

    status : Mapped[str] = mapped_column(String(20), nullable = False)
    clicks : Mapped[list["Clicks"]] = relationship(
        back_populates="links",
        cascade="all, delete-orphan"
    )

class Clicks(Base):
    __tablename__ = "clicks"

    click_id : Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    link_id : Mapped[int] = mapped_column(ForeignKey("links.link_id"), nullable=False, index= True)
    timestamp : Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ip : Mapped[str] = mapped_column(String(20), nullable=False)
    user_agent : Mapped[str] = mapped_column(String(255), nullable = False)

    links : Mapped[Links] = relationship(
        back_populates="clicks"
    )
