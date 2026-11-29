"""Users and server-side login sessions."""

from datetime import datetime

from sqlmodel import Field, SQLModel

from app.core.models import created_at_field, utc_field


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: int | None = Field(default=None, primary_key=True)
    username: str = Field(max_length=64, unique=True, index=True)
    password_hash: str = Field(max_length=255)
    created_at: datetime = created_at_field()


class AuthSession(SQLModel, table=True):
    __tablename__ = "auth_sessions"

    id: int | None = Field(default=None, primary_key=True)
    token_hash: str = Field(max_length=64, unique=True, index=True)
    user_id: int = Field(foreign_key="users.id", index=True, ondelete="CASCADE")
    csrf_token: str = Field(max_length=64)
    user_agent: str = Field(default="", max_length=255)
    label: str = Field(default="", max_length=64)
    created_at: datetime = created_at_field()
    last_seen_at: datetime = utc_field()
    expires_at: datetime = utc_field(index=True)
