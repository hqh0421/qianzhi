from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.model import BaseSchema


CatalogSource = Literal["official", "verified", "community", "workspace"]
CatalogAvailability = Literal["available", "planned"]


class IntegrationCatalogItem(BaseSchema):
    id: str = Field(..., min_length=1, max_length=64, pattern="^[a-z][a-z0-9_-]{0,63}$")
    name: str = Field(..., min_length=1, max_length=100)
    publisher: str = Field(..., min_length=1, max_length=100)
    description: str = Field(..., min_length=1, max_length=500)
    category: str = Field(..., min_length=1, max_length=64)
    source: CatalogSource
    icon_key: str = Field(..., min_length=1, max_length=64, alias="iconKey")
    component_types: list[Literal["connector", "mcp", "skill"]] = Field(alias="componentTypes")
    action_count: int = Field(default=0, ge=0, alias="actionCount")
    availability: CatalogAvailability
    risk_level: Literal["read", "write", "external"] = Field(alias="riskLevel")


class IntegrationCatalogResponse(BaseSchema):
    items: list[IntegrationCatalogItem]
    total_count: int = Field(ge=0, alias="totalCount")
    categories: list[str]
    sources: list[CatalogSource]
