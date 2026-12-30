from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class APIResponse(BaseModel, Generic[T]):
    success: bool = True
    message: str = "Request successful"
    data: T | None = None


class ErrorResponse(BaseModel):
    success: bool = False
    message: str
    code: str


class TimestampMixin(BaseModel):
    model_config = ConfigDict(from_attributes=True)
