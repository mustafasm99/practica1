from sqlmodel import Field

from app.models.base_model import DbBaseModel


class Tenant(DbBaseModel, table=True):
    """A customer company. Every user, ticket and notification belongs to exactly one tenant."""

    __tablename__ = "tenants"

    name: str = Field(max_length=200)
