import csv
import io
from urllib.parse import urljoin

import httpx
from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session, selectinload

from ..database import SessionLocal
from ..models import LinkResult, Scan
from ..schemas import ScanOut, ScanRequest
from ..services.link_checker import check_links
from ..services.scraper import extract_links
from ..services.url_validator import validate_public_url

router = APIRouter(prefix="/api/scans", tags=["scans"])


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


async def fetch_page(url: str) -> tuple[str, str]:
    current = url
    timeout = httpx.Timeout(15.0, connect=6.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False, trust_env=False,
                                 headers={"User-Agent": "DeadLinkDetective/1.0 (+local link audit)"}) as client:
        for _ in range(6):
            validate_public_url(current)
            async with client.stream("GET", current) as response:
                if response.is_redirect and response.headers.get("location"):
                    current = urljoin(str(response.url), response.headers["location"])
                    continue
                if response.status_code < 200 or response.status_code >= 300:
                    raise HTTPException(status_code=422, detail=f"The webpage returned HTTP {response.status_code}.")
                content_type = response.headers.get("content-type", "")
                if content_type and "text/html" not in content_type and "application/xhtml+xml" not in content_type:
                    raise HTTPException(status_code=422, detail="The submitted URL did not return an HTML webpage.")
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > 2_000_000:
                        raise HTTPException(status_code=413, detail="The webpage is larger than the 2 MB scan limit.")
                encoding = response.encoding or "utf-8"
                return body.decode(encoding, errors="replace"), str(response.url)
    raise HTTPException(status_code=422, detail="The webpage redirected too many times.")


@router.post("", response_model=ScanOut, status_code=201)
async def create_scan(request: ScanRequest, db: Session = Depends(get_db)):
    submitted = str(request.url)
    validate_public_url(submitted)
    html, final_page_url = await fetch_page(submitted)
    links = extract_links(html, final_page_url)
    results = await check_links(links)
    counts = {name: sum(item["classification"] == name for item in results) for name in
              ("Working", "Redirected", "Broken", "Inaccessible", "Unknown")}
    scan = Scan(submitted_url=submitted, total_links=len(results), working_count=counts["Working"],
                redirected_count=counts["Redirected"], broken_count=counts["Broken"],
                inaccessible_count=counts["Inaccessible"], unknown_count=counts["Unknown"])
    scan.results = [LinkResult(**item) for item in results]
    db.add(scan)
    db.commit()
    db.refresh(scan)
    return db.query(Scan).options(selectinload(Scan.results)).filter(Scan.scan_id == scan.scan_id).one()


@router.get("", response_model=list[ScanOut])
def list_scans(db: Session = Depends(get_db)):
    return db.query(Scan).options(selectinload(Scan.results)).order_by(Scan.scan_date.desc()).limit(100).all()


@router.get("/{scan_id}", response_model=ScanOut)
def get_scan(scan_id: int, db: Session = Depends(get_db)):
    scan = db.query(Scan).options(selectinload(Scan.results)).filter(Scan.scan_id == scan_id).first()
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found.")
    return scan


@router.delete("/{scan_id}", status_code=204)
def delete_scan(scan_id: int, db: Session = Depends(get_db)):
    scan = db.get(Scan, scan_id)
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found.")
    db.delete(scan)
    db.commit()
    return Response(status_code=204)


@router.get("/{scan_id}/export")
def export_scan(scan_id: int, db: Session = Depends(get_db)):
    scan = db.query(Scan).options(selectinload(Scan.results)).filter(Scan.scan_id == scan_id).first()
    if not scan:
        raise HTTPException(status_code=404, detail="Scan not found.")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["Original URL", "Extracted hyperlink", "Link type", "HTTP status", "Classification", "Final URL", "Error details"])
    for item in scan.results:
        writer.writerow([scan.submitted_url, item.url, item.link_type, item.http_status or "", item.classification, item.final_url or "", item.error_message or ""])
    return Response(content="\ufeff" + output.getvalue(), media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="deadlink-scan-{scan_id}.csv"'})
