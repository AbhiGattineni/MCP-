## Internal Leave Tracking (MCP)

This folder contains a lightweight, internal leave-tracking template for the MCP team.

### Files

- **`leave_requests.csv`**: Primary tracker (one row per leave request).
- **`leave_types.csv`**: Controlled vocabulary for leave types.
- **`employees.csv`**: Optional employee roster for consistent names/IDs.

### How to use

- **Add a request**: Append a new row to `leave_requests.csv`.
- **Update status**: Change the `status` field to `approved` / `rejected` / `cancelled` when a decision is made.
- **Partial days**: Use `start_time` / `end_time` (24h, local time) and set `is_half_day` if applicable.
- **Remote-friendly**: Store only the minimum needed; avoid medical details in `notes`.

### Conventions

- **Dates**: `YYYY-MM-DD`
- **Times**: `HH:MM` (24-hour). Leave blank for full-day requests.
- **IDs**: Keep `employee_id` stable; avoid renaming people in historical rows.

### Example workflow

1. Employee submits a request row with `status=pending`.
2. Manager updates `status` and optionally `approved_by` and `decision_date`.
3. If plans change, set `status=cancelled` and fill `cancelled_date`.

