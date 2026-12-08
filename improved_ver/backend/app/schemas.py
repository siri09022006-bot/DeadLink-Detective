from datetime import datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field


class ScanRequest(BaseModel):
    url: AnyHttpUrl
    # Defaults keep the original single-page behaviour; the frontend lets the user raise them.
    max_depth: int = Field(default=0, ge=0, le=3, description="0 = only the submitted page")
    max_pages: int = Field(default=10, ge=1, le=50, description="Upper limit of pages fetched")


class RedirectHop(BaseModel):
    url: str
    status: int | None = None


class LinkOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    result_id: int
    url: str
    link_type: Literal["Internal", "External"]
    http_status: int | None
    classification: str
    final_url: str | None
    error_message: str | None
    resource_type: Literal["Link", "Image", "Anchor"] = "Link"
    source_page: str | None = None
    redirect_chain: list[RedirectHop] | None = None
    redirect_loop: bool = False


class ScanSummaryOut(BaseModel):
    """A scan without its result rows (used for the history list)."""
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
    crawl_depth: int = 0
    max_pages: int = 1
    pages_discovered: int = 1
    pages_scanned: int = 1
    images_checked: int = 0
    broken_images: int = 0
    anchors_checked: int = 0
    broken_anchors: int = 0


class ScanOut(ScanSummaryOut):
    results: list[LinkOut] = Field(default_factory=list)


class ComparisonItem(BaseModel):
    url: str
    resource_type: str
    source_page: str | None = None
    classification: str | None = None          # state in the current scan (None = not found any more)
    previous_classification: str | None = None  # state in the earlier scan (None = was not found)
    http_status: int | None = None
    final_url: str | None = None
    error_message: str | None = None


class ComparisonOut(BaseModel):
    current_scan_id: int
    previous_scan_id: int | None = None
    current_date: datetime
    previous_date: datetime | None = None
    warning: str | None = None
    newly_broken: list[ComparisonItem] = Field(default_factory=list)
    fixed: list[ComparisonItem] = Field(default_factory=list)
    still_broken: list[ComparisonItem] = Field(default_factory=list)
    new_redirects: list[ComparisonItem] = Field(default_factory=list)
    no_longer_found: list[ComparisonItem] = Field(default_factory=list)
