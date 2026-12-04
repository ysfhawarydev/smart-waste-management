"""HTTP input and envelope schemas."""

from dataclasses import dataclass
from datetime import date
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from .models import MAX_SEED, DayType, DemandMode, OptimizationResult


class PredictionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    day_type: DayType


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mode: DemandMode = "ann"
    seed: Annotated[int, Field(strict=True, ge=0, le=MAX_SEED)] = 42
    day_type: DayType | None = None
    reference_date: date | None = None


class ErrorField(BaseModel):
    location: list[str | int]
    message: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    fields: list[ErrorField] = Field(default_factory=list)


class ErrorResponse(BaseModel):
    error: ErrorDetail


@dataclass(frozen=True, slots=True)
class RunResponse:
    run_id: UUID
    result: OptimizationResult
