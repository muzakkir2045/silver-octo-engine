from __future__ import annotations

from datetime import UTC, datetime, timedelta
from sqlalchemy import DateTime, ForeignKey, Integer, String, Enum as SQLEnum, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from database import Base
from enum import Enum

class status_state(str, Enum):
    Active = "Active"
    Disabled = "Disabled"
    Expired = "Expired"

class User(Base):
    __tablename__ = "users"
    id : Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    username : Mapped[str] = mapped_column(String(255), unique=True, nullable=False)

    email : Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    password_hash : Mapped[str] = mapped_column(String(200), nullable=False)
    date : Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda : datetime.now(UTC)
    )

    links : Mapped[list["Links"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan"
    )

    clicks : Mapped[list["Clicks"]] = relationship(
        back_populates="user",
        cascade="all, delete-orphan"
    )

class Links(Base):
    __tablename__ = "links"

    link_id : Mapped[int] = mapped_column(Integer, primary_key=True, index= True)
    user_id : Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    shortcode : Mapped[str] = mapped_column(String(150), unique=True, nullable=False, index=True)
    custom_alias : Mapped[str | None] = mapped_column(String(100), unique=True, nullable=True )
    long_url : Mapped[str] = mapped_column(String(255), nullable=False)
    creation_date : Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda : datetime.now(UTC)
    )
    expiration_date : Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default= lambda : datetime.now(UTC) + timedelta(days=10)
    )
    status : Mapped[status_state] = mapped_column(SQLEnum(status_state), nullable=False)

    user : Mapped[User] = relationship(
        back_populates="links"
    )
    clicks : Mapped[list["Clicks"]] = relationship(
        back_populates="links",
        cascade="all, delete-orphan"
    )
    __table_args__ = (UniqueConstraint("user_id", "long_url"), )

class Clicks(Base):
    __tablename__ = "clicks"

    click_id : Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    link_id : Mapped[int] = mapped_column(ForeignKey("links.link_id"), nullable=False, index= True)
    user_id : Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    timestamp : Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    ip : Mapped[str] = mapped_column(String(20), nullable=False)
    user_agent : Mapped[str] = mapped_column(String(255), nullable = False)

    user : Mapped[User] = relationship(
        back_populates="clicks"
    )
    links : Mapped[Links] = relationship(
        back_populates="clicks"
    )
