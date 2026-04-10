import argparse
import csv
import json
import os
import re
from datetime import datetime, date
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import FastAPI
from mcp.server.fastmcp import FastMCP


LEAVE_REQUEST_HEADERS = [
    "request_id",
    "employee_id",
    "employee_name",
    "leave_type_code",
    "start_date",
    "end_date",
    "start_time",
    "end_time",
    "is_half_day",
    "days_requested",
    "reason",
    "status",
    "requested_at",
    "approved_by",
    "decision_date",
    "cancelled_date",
    "notes",
]

VALID_STATUSES = {"pending", "approved", "rejected", "cancelled"}

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def tracking_dir() -> Path:
    env = os.environ.get("LEAVE_TRACKING_DIR")
    if env:
        return Path(env)
    # default: repo-root/internal/leave-tracking relative to this folder
    return (Path(__file__).resolve().parents[1] / "internal" / "leave-tracking").resolve()


def csv_path(filename: str) -> Path:
    return tracking_dir() / filename


def now_iso() -> str:
    return datetime.utcnow().replace(microsecond=0).isoformat() + "Z"


def today_iso() -> str:
    return date.today().isoformat()


def normalize_status(status: str) -> str:
    v = (status or "").strip().lower()
    if not v:
        return "pending"
    if v not in VALID_STATUSES:
        raise ValueError("Invalid status. Use pending|approved|rejected|cancelled.")
    return v


def require_non_empty(field: str, value: Optional[str]) -> str:
    v = (value or "").strip()
    if not v:
        raise ValueError(f"{field} is required")
    return v


def require_iso_date(field: str, value: Optional[str]) -> str:
    v = require_non_empty(field, value)
    if not DATE_RE.match(v):
        raise ValueError(f"{field} must be YYYY-MM-DD")
    # Validate actual calendar date
    try:
        date.fromisoformat(v)
    except ValueError:
        raise ValueError(f"{field} must be a valid calendar date (YYYY-MM-DD)")
    return v


def load_employee_ids() -> set[str]:
    return {((r.get("employee_id") or "").strip()) for r in read_csv_records("employees.csv")} - {""}


def get_employee_display_name(employee_id: str) -> Optional[str]:
    for r in read_csv_records("employees.csv"):
        if (r.get("employee_id") or "").strip() == employee_id:
            name = (r.get("display_name") or "").strip()
            return name if name else None
    return None


def load_leave_type_codes() -> set[str]:
    return {((r.get("leave_type_code") or "").strip()) for r in read_csv_records("leave_types.csv")} - {""}


def ensure_leave_requests_initialized() -> None:
    p = csv_path("leave_requests.csv")
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        return
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LEAVE_REQUEST_HEADERS)
        w.writeheader()


def read_csv_records(filename: str) -> List[Dict[str, str]]:
    p = csv_path(filename)
    if not p.exists():
        return []
    with p.open("r", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        return [dict(row) for row in reader if any((row or {}).values())]


def write_csv_records(filename: str, records: List[Dict[str, Any]], headers: List[str]) -> None:
    p = csv_path(filename)
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
        w.writeheader()
        for r in records:
            row = {h: ("" if r.get(h) is None else str(r.get(h))) for h in headers}
            w.writerow(row)


def generate_next_request_id(existing: List[Dict[str, str]]) -> str:
    max_n = 0
    for r in existing:
        m = re.match(r"^LR-(\d+)$", (r.get("request_id") or "").strip(), flags=re.IGNORECASE)
        if not m:
            continue
        try:
            n = int(m.group(1))
            max_n = max(max_n, n)
        except ValueError:
            continue
    return f"LR-{max_n + 1:04d}"


mcp = FastMCP("leave-tracking-py", json_response=True)
app = FastAPI()
app.mount("/mcp", mcp.streamable_http_app())


@mcp.tool()
def leave_list_requests(
    status: Optional[str] = None,
    employee_id: Optional[str] = None,
    leave_type_code: Optional[str] = None,
    start_date_from: Optional[str] = None,
    start_date_to: Optional[str] = None,
    limit: Optional[int] = None,
) -> Dict[str, Any]:
    """List leave requests (optionally filtered)."""
    ensure_leave_requests_initialized()
    rows = read_csv_records("leave_requests.csv")

    out = rows
    if status is not None:
        s = normalize_status(status)
        out = [r for r in out if normalize_status(r.get("status", "")) == s]
    if employee_id:
        out = [r for r in out if (r.get("employee_id") or "") == employee_id]
    if leave_type_code:
        out = [r for r in out if (r.get("leave_type_code") or "") == leave_type_code]
    if start_date_from:
        out = [r for r in out if (r.get("start_date") or "") >= start_date_from]
    if start_date_to:
        out = [r for r in out if (r.get("start_date") or "") <= start_date_to]
    if limit:
        out = out[: max(0, min(int(limit), 1000))]

    return {"tracking_dir": str(tracking_dir()), "count": len(out), "requests": out}


@mcp.tool()
def leave_create_request(
    employee_id: str,
    employee_name: str,
    leave_type_code: str,
    start_date: str,
    end_date: str,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    is_half_day: bool = False,
    days_requested: Optional[float] = None,
    reason: Optional[str] = None,
    notes: Optional[str] = None,
    request_id: Optional[str] = None,
    requested_at: Optional[str] = None,
) -> Dict[str, Any]:
    """Create a new leave request (appends a row).

    **Assistant / client policy:** Do not call this tool until the user's message explicitly
    includes all of: **employee_id**, **employee_name**, **leave_type_code**, **start_date**,
    **end_date** (or the user clearly confirms each in the same turn). If anything is missing,
    ask the user first—do not invent values.

    **Validation:** YYYY-MM-DD dates with end_date >= start_date; employee_id and leave_type_code
    must exist in employees.csv / leave_types.csv when those files are non-empty;
    **employee_name** must match the roster **display_name** for that employee_id (case-insensitive).
    """
    ensure_leave_requests_initialized()
    rows = read_csv_records("leave_requests.csv")

    employee_id = require_non_empty("employee_id", employee_id)
    employee_name = require_non_empty("employee_name", employee_name)
    leave_type_code = require_non_empty("leave_type_code", leave_type_code)
    start_date = require_iso_date("start_date", start_date)
    end_date = require_iso_date("end_date", end_date)
    if end_date < start_date:
        raise ValueError("end_date must be >= start_date")

    # Hard validation against reference data so the assistant can't invent values.
    known_employees = load_employee_ids()
    if known_employees and employee_id not in known_employees:
        raise ValueError(
            f"Unknown employee_id '{employee_id}'. Use leave_list_employees to pick a valid employee_id."
        )
    roster_name = get_employee_display_name(employee_id)
    if roster_name and employee_name.strip().casefold() != roster_name.casefold():
        raise ValueError(
            f"employee_name must match roster display_name for {employee_id!r}: expected {roster_name!r}, got {employee_name!r}. Use leave_list_employees."
        )
    known_types = load_leave_type_codes()
    if known_types and leave_type_code not in known_types:
        raise ValueError(
            f"Unknown leave_type_code '{leave_type_code}'. Use leave_list_leave_types to pick a valid code."
        )

    rid = (request_id or "").strip() or generate_next_request_id(rows)
    if any((r.get("request_id") or "") == rid for r in rows):
        raise ValueError(f"request_id already exists: {rid}")

    record: Dict[str, Any] = {
        "request_id": rid,
        "employee_id": employee_id,
        "employee_name": employee_name,
        "leave_type_code": leave_type_code,
        "start_date": start_date,
        "end_date": end_date,
        "start_time": start_time or "",
        "end_time": end_time or "",
        "is_half_day": str(bool(is_half_day)).lower(),
        "days_requested": "" if days_requested is None else str(days_requested),
        "reason": reason or "",
        "status": "pending",
        "requested_at": requested_at or now_iso(),
        "approved_by": "",
        "decision_date": "",
        "cancelled_date": "",
        "notes": notes or "",
    }

    rows.append({k: str(v) for k, v in record.items()})
    write_csv_records("leave_requests.csv", rows, LEAVE_REQUEST_HEADERS)
    return {"created": record}


@mcp.tool()
def leave_update_request_status(
    request_id: str,
    status: str,
    approved_by: Optional[str] = None,
    decision_date: Optional[str] = None,
    cancelled_date: Optional[str] = None,
    notes: Optional[str] = None,
) -> Dict[str, Any]:
    """Update the status of an existing leave request."""
    ensure_leave_requests_initialized()
    rows = read_csv_records("leave_requests.csv")

    rid = (request_id or "").strip()
    if not rid:
        raise ValueError("request_id is required")

    idx = next((i for i, r in enumerate(rows) if (r.get("request_id") or "") == rid), -1)
    if idx < 0:
        raise ValueError(f"request_id not found: {rid}")

    next_status = normalize_status(status)
    row = dict(rows[idx])
    row["status"] = next_status

    if next_status in {"approved", "rejected"}:
        row["approved_by"] = approved_by or row.get("approved_by", "") or ""
        row["decision_date"] = decision_date or row.get("decision_date", "") or today_iso()
        row["cancelled_date"] = ""
    elif next_status == "cancelled":
        row["cancelled_date"] = cancelled_date or row.get("cancelled_date", "") or today_iso()

    if notes is not None:
        row["notes"] = notes

    rows[idx] = row
    write_csv_records("leave_requests.csv", rows, LEAVE_REQUEST_HEADERS)
    return {"updated": row}


@mcp.tool()
def leave_list_leave_types(limit: Optional[int] = None) -> Dict[str, Any]:
    """List supported leave types (from leave_types.csv)."""
    rows = read_csv_records("leave_types.csv")
    if limit:
        rows = rows[: max(0, min(int(limit), 1000))]
    return {"count": len(rows), "leave_types": rows}


@mcp.tool()
def leave_list_employees(employment_status: Optional[str] = None, limit: Optional[int] = None) -> Dict[str, Any]:
    """List employees (from employees.csv)."""
    rows = read_csv_records("employees.csv")
    if employment_status:
        rows = [r for r in rows if (r.get("employment_status") or "") == employment_status]
    if limit:
        rows = rows[: max(0, min(int(limit), 2000))]
    return {"count": len(rows), "employees": rows}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stdio", action="store_true", help="Run as MCP stdio server (best for Cursor local).")
    parser.add_argument("--http", action="store_true", help="Run HTTP server exposing /mcp via FastAPI.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    if args.stdio:
        mcp.run()
        return

    if args.http:
        import uvicorn

        uvicorn.run(app, host=args.host, port=args.port, log_level="info")
        return

    # default to stdio for convenience
    mcp.run()


if __name__ == "__main__":
    main()

