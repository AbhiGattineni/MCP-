## MCP Leave Tracking Server

This is a local MCP server that exposes leave tracking as callable tools, backed by the CSV files in:

- `internal/leave-tracking/leave_requests.csv`
- `internal/leave-tracking/leave_types.csv`
- `internal/leave-tracking/employees.csv`

### Install

From this folder:

```bash
npm install
```

### Run (manual)

```bash
npm start
```

### Configure in Claude Desktop

Add a server entry pointing to this script. Example (Windows):

```json
{
  "mcpServers": {
    "leave-tracking": {
      "command": "node",
      "args": [
        "C:\\\\Users\\\\abhis\\\\Documents\\\\Project Source code\\\\calude desktop mcp\\\\mcp-leave-tracking-server\\\\server.js"
      ],
      "env": {
        "LEAVE_TRACKING_DIR": "C:\\\\Users\\\\abhis\\\\Documents\\\\Project Source code\\\\calude desktop mcp\\\\internal\\\\leave-tracking"
      }
    }
  }
}
```

### Tools exposed

- `leave_list_requests`
- `leave_create_request`
- `leave_update_request_status`
- `leave_list_leave_types`
- `leave_list_employees`

### Agent behavior (Cursor / assistants)

- **Server validation:** `leave_create_request` rejects unknown `employee_id` / `leave_type_code` (when `employees.csv` / `leave_types.csv` exist and are non-empty), invalid `YYYY-MM-DD` dates, and **`employee_name` that does not match** roster `display_name` for that `employee_id`.
- **Prompt convention:** The user must supply **`employee_id`**, **`employee_name`**, **`leave_type_code`**, **`start_date`**, **`end_date`** before you call the tool. If anything is missing, **ask**—do not guess. Use `leave_list_employees` / `leave_list_leave_types` to list valid codes when helping them choose.

### Notes

- This server uses `LEAVE_TRACKING_DIR` to locate the CSV files.
- It creates `leave_requests.csv` headers if missing.
- It uses simple CSV parsing/writing suitable for internal tracking.

