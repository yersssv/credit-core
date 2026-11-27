import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import JSON, Column
from sqlmodel import Field, Session, SQLModel, create_engine

from scp.config import settings


def utcnow():
    return datetime.now(timezone.utc)


def new_id():
    return uuid.uuid4().hex[:12]


class Application(SQLModel, table=True):
    id: str = Field(default_factory=new_id, primary_key=True)
    owner: str = Field(index=True)
    status: str = Field(default="DRAFT", index=True)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(default_factory=utcnow)
    payload: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    statement: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    enrichment: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    scoring: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    decision: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    issues: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))


class ApplicationEvent(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    application_id: str = Field(index=True)
    ts: datetime = Field(default_factory=utcnow)
    type: str
    from_status: Optional[str] = None
    to_status: Optional[str] = None
    actor: str = "system"
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))


settings.data_dir.mkdir(parents=True, exist_ok=True)
connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
engine = create_engine(settings.database_url, connect_args=connect_args)


def init_db():
    SQLModel.metadata.create_all(engine)


def get_session():
    with Session(engine) as session:
        yield session


class AssistantConversation(SQLModel, table=True):
    owner: str = Field(primary_key=True)
    profile: dict[str, Any] = Field(default_factory=dict, sa_column=Column(JSON))
    messages: list[dict[str, Any]] = Field(default_factory=list, sa_column=Column(JSON))
    last_advice: Optional[dict[str, Any]] = Field(default=None, sa_column=Column(JSON))
    updated_at: datetime = Field(default_factory=utcnow)
