from datetime import datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class ScanRequest(BaseModel):
    url: AnyHttpUrl


class LinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    result_id: int
    url: str
    link_type: Literal["Internal", "External"]
    http_status: int | None
    classification: str
    final_url: str | None
    error_message: str | None


class ScanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    scan_id: int
    submitted_url: str
    scan_date: datetime
    total_links: int
    working_count: int
    redirected_count: int
    broken_count: int
    inaccessible_count: int
    unknown_count: int
    results: list[LinkOut] = Field(default_factory=list)
