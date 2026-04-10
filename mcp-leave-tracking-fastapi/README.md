## MCP Leave Tracking (FastAPI + Python)

This is a **second** leave-tracking MCP server (Python) that can run:

- **stdio** (best for local Cursor integration), or
- **Streamable HTTP** via FastAPI mounted at `http://127.0.0.1:8000/mcp`

It uses the same CSV backing store as the Node server:

- `internal/leave-tracking/leave_requests.csv`
- `internal/leave-tracking/leave_types.csv`
- `internal/leave-tracking/employees.csv`

### Install

```bash
python -m venv .venv
.venv\\Scripts\\activate
pip install -r requirements.txt
```

### Run in Cursor (stdio)

Add this to Cursor MCP settings (stdio transport):

```json
{
  "mcpServers": {
    "leave-tracking-py": {
      "command": "python",
      "args": [
        "C:\\\\Users\\\\abhis\\\\Documents\\\\Project Source code\\\\calude desktop mcp\\\\mcp-leave-tracking-fastapi\\\\server.py",
        "--stdio"
      ],
      "env": {
        "LEAVE_TRACKING_DIR": "C:\\\\Users\\\\abhis\\\\Documents\\\\Project Source code\\\\calude desktop mcp\\\\internal\\\\leave-tracking"
      }
    }
  }
}
```

### Run as HTTP server (FastAPI)

```bash
set LEAVE_TRACKING_DIR=C:\Users\abhis\Documents\Project Source code\calude desktop mcp\internal\leave-tracking
python server.py --http --host 127.0.0.1 --port 8000
```

Then in Cursor MCP settings, add a server with URL:

- `http://127.0.0.1:8000/mcp`

### Tools

- `leave_list_requests`
- `leave_create_request`
- `leave_update_request_status`
- `leave_list_leave_types`
- `leave_list_employees`

### Agent behavior (Cursor / assistants)

- **Server validation:** `leave_create_request` rejects unknown `employee_id` / `leave_type_code` (when `employees.csv` / `leave_types.csv` exist and are non-empty), invalid `YYYY-MM-DD` dates, and **`employee_name` that does not match** roster `display_name` for that `employee_id`.
- **Prompt convention:** The user must supply **`employee_id`**, **`employee_name`**, **`leave_type_code`**, **`start_date`**, **`end_date`** before you call the tool. If anything is missing, **ask**—do not guess. Use `leave_list_employees` / `leave_list_leave_types` to list valid codes when helping them choose.

