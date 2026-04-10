import fs from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { parse as csvParse } from "csv-parse/sync";
import { stringify as csvStringify } from "csv-stringify/sync";

import { McpServer } from "@modelcontextprotocol/sdk/server/mcp.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { z } from "zod";

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

function getTrackingDir() {
  return (
    process.env.LEAVE_TRACKING_DIR ??
    path.resolve(__dirname, "..", "internal", "leave-tracking")
  );
}

function csvPath(filename) {
  return path.join(getTrackingDir(), filename);
}

async function fileExists(p) {
  try {
    await fs.access(p);
    return true;
  } catch {
    return false;
  }
}

async function readCsvRecords(filename) {
  const p = csvPath(filename);
  if (!(await fileExists(p))) return [];
  const raw = await fs.readFile(p, "utf8");
  const trimmed = raw.trim();
  if (!trimmed) return [];
  return csvParse(trimmed, {
    columns: true,
    skip_empty_lines: true,
    relax_column_count: true,
    trim: true,
  });
}

async function writeCsvRecords(filename, records, headerOrder) {
  const p = csvPath(filename);
  await fs.mkdir(path.dirname(p), { recursive: true });
  const columns =
    headerOrder ??
    Array.from(
      records.reduce((s, r) => {
        for (const k of Object.keys(r)) s.add(k);
        return s;
      }, new Set())
    );

  const csv = csvStringify(records, { header: true, columns });
  await fs.writeFile(p, csv, "utf8");
}

const LEAVE_REQUEST_HEADERS = [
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
];

function nowIsoDateTime() {
  return new Date().toISOString();
}

function todayIsoDate() {
  return new Date().toISOString().slice(0, 10);
}

function normalizeStatus(s) {
  const v = String(s ?? "").toLowerCase().trim();
  if (!v) return "pending";
  if (["pending", "approved", "rejected", "cancelled"].includes(v)) return v;
  throw new Error(`Invalid status '${s}'. Use pending|approved|rejected|cancelled.`);
}

function ensureRequestId(id) {
  const v = String(id ?? "").trim();
  if (!v) throw new Error("request_id is required.");
  return v;
}

function generateNextRequestId(existing) {
  let max = 0;
  for (const r of existing) {
    const m = String(r.request_id ?? "").match(/^LR-(\d+)$/i);
    if (!m) continue;
    const n = Number.parseInt(m[1], 10);
    if (Number.isFinite(n)) max = Math.max(max, n);
  }
  const next = String(max + 1).padStart(4, "0");
  return `LR-${next}`;
}

const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

function requireIsoDate(field, value) {
  const v = String(value ?? "").trim();
  if (!v) throw new Error(`${field} is required`);
  if (!DATE_RE.test(v)) throw new Error(`${field} must be YYYY-MM-DD`);
  const d = new Date(v + "T12:00:00Z");
  if (Number.isNaN(d.getTime())) throw new Error(`${field} must be a valid calendar date (YYYY-MM-DD)`);
  const [y, mo, da] = v.split("-").map((x) => Number.parseInt(x, 10));
  if (d.getUTCFullYear() !== y || d.getUTCMonth() + 1 !== mo || d.getUTCDate() !== da) {
    throw new Error(`${field} must be a valid calendar date (YYYY-MM-DD)`);
  }
  return v;
}

function loadEmployeeIds(rows) {
  const s = new Set();
  for (const r of rows) {
    const id = String(r.employee_id ?? "").trim();
    if (id) s.add(id);
  }
  return s;
}

function loadLeaveTypeCodes(rows) {
  const s = new Set();
  for (const r of rows) {
    const c = String(r.leave_type_code ?? "").trim();
    if (c) s.add(c);
  }
  return s;
}

function getEmployeeDisplayName(employeeRows, employeeId) {
  const id = String(employeeId ?? "").trim();
  for (const r of employeeRows) {
    if (String(r.employee_id ?? "").trim() === id) {
      const n = String(r.display_name ?? "").trim();
      return n || null;
    }
  }
  return null;
}

async function ensureLeaveRequestsFileInitialized() {
  const p = csvPath("leave_requests.csv");
  if (await fileExists(p)) return;
  await writeCsvRecords("leave_requests.csv", [], LEAVE_REQUEST_HEADERS);
}

const server = new McpServer({
  name: "leave-tracking",
  version: "0.1.0",
});

server.tool(
  "leave_list_requests",
  "List leave requests (optionally filtered).",
  {
    status: z
      .enum(["pending", "approved", "rejected", "cancelled"])
      .optional()
      .describe("Filter by request status"),
    employee_id: z.string().optional().describe("Filter by employee_id"),
    leave_type_code: z.string().optional().describe("Filter by leave_type_code"),
    start_date_from: z.string().optional().describe("Filter start_date >= (YYYY-MM-DD)"),
    start_date_to: z.string().optional().describe("Filter start_date <= (YYYY-MM-DD)"),
    limit: z.number().int().positive().max(1000).optional().describe("Max rows"),
  },
  async (args) => {
    await ensureLeaveRequestsFileInitialized();
    const rows = await readCsvRecords("leave_requests.csv");

    let out = rows;
    if (args.status) out = out.filter((r) => normalizeStatus(r.status) === args.status);
    if (args.employee_id) out = out.filter((r) => String(r.employee_id ?? "") === args.employee_id);
    if (args.leave_type_code)
      out = out.filter((r) => String(r.leave_type_code ?? "") === args.leave_type_code);
    if (args.start_date_from)
      out = out.filter((r) => String(r.start_date ?? "") >= args.start_date_from);
    if (args.start_date_to)
      out = out.filter((r) => String(r.start_date ?? "") <= args.start_date_to);
    if (args.limit) out = out.slice(0, args.limit);

    return {
      content: [
        {
          type: "text",
          text: JSON.stringify(
            {
              tracking_dir: getTrackingDir(),
              count: out.length,
              requests: out,
            },
            null,
            2
          ),
        },
      ],
    };
  }
);

server.tool(
  "leave_create_request",
  "Create a new leave request (appends a row). Policy: do not call until the user has explicitly provided employee_id, employee_name, leave_type_code, start_date, end_date (same turn or clearly confirmed). Validates: employee_id and leave_type_code against CSVs; YYYY-MM-DD dates; employee_name must match roster display_name for that employee_id (case-insensitive).",
  {
    employee_id: z.string().min(1),
    employee_name: z.string().min(1),
    leave_type_code: z.string().min(1),
    start_date: z.string().min(10).describe("YYYY-MM-DD"),
    end_date: z.string().min(10).describe("YYYY-MM-DD"),
    start_time: z.string().optional().describe("HH:MM (optional)"),
    end_time: z.string().optional().describe("HH:MM (optional)"),
    is_half_day: z.boolean().optional().default(false),
    days_requested: z.number().positive().optional().describe("Optional; can be calculated externally"),
    reason: z.string().optional(),
    notes: z.string().optional(),
    request_id: z.string().optional().describe("Optional; auto-generated if omitted"),
    requested_at: z.string().optional().describe("ISO timestamp; defaults to now"),
  },
  async (args) => {
    await ensureLeaveRequestsFileInitialized();
    const rows = await readCsvRecords("leave_requests.csv");

    const startDate = requireIsoDate("start_date", args.start_date);
    const endDate = requireIsoDate("end_date", args.end_date);
    if (endDate < startDate) throw new Error("end_date must be >= start_date");

    const employees = await readCsvRecords("employees.csv");
    const knownEmployees = loadEmployeeIds(employees);
    const eid = String(args.employee_id ?? "").trim();
    if (knownEmployees.size > 0 && !knownEmployees.has(eid)) {
      throw new Error(
        `Unknown employee_id '${args.employee_id}'. Use leave_list_employees to pick a valid employee_id.`
      );
    }
    const rosterName = getEmployeeDisplayName(employees, eid);
    if (rosterName) {
      const got = String(args.employee_name ?? "").trim();
      if (got.toLowerCase() !== rosterName.toLowerCase()) {
        throw new Error(
          `employee_name must match roster display_name for '${eid}': expected '${rosterName}', got '${got}'. Use leave_list_employees.`
        );
      }
    }

    const leaveTypes = await readCsvRecords("leave_types.csv");
    const knownTypes = loadLeaveTypeCodes(leaveTypes);
    if (knownTypes.size > 0 && !knownTypes.has(String(args.leave_type_code ?? "").trim())) {
      throw new Error(
        `Unknown leave_type_code '${args.leave_type_code}'. Use leave_list_leave_types to pick a valid code.`
      );
    }

    const request_id = (args.request_id && String(args.request_id).trim()) || generateNextRequestId(rows);
    if (rows.some((r) => String(r.request_id ?? "") === request_id)) {
      throw new Error(`request_id already exists: ${request_id}`);
    }

    const record = {
      request_id,
      employee_id: args.employee_id,
      employee_name: args.employee_name,
      leave_type_code: args.leave_type_code,
      start_date: startDate,
      end_date: endDate,
      start_time: args.start_time ?? "",
      end_time: args.end_time ?? "",
      is_half_day: String(Boolean(args.is_half_day)),
      days_requested: args.days_requested ?? "",
      reason: args.reason ?? "",
      status: "pending",
      requested_at: args.requested_at ?? nowIsoDateTime(),
      approved_by: "",
      decision_date: "",
      cancelled_date: "",
      notes: args.notes ?? "",
    };

    rows.push(record);
    await writeCsvRecords("leave_requests.csv", rows, LEAVE_REQUEST_HEADERS);

    return {
      content: [{ type: "text", text: JSON.stringify({ created: record }, null, 2) }],
    };
  }
);

server.tool(
  "leave_update_request_status",
  "Update the status of an existing leave request.",
  {
    request_id: z.string().min(1),
    status: z.enum(["pending", "approved", "rejected", "cancelled"]),
    approved_by: z.string().optional().describe("Recommended for approved/rejected"),
    decision_date: z.string().optional().describe("YYYY-MM-DD; defaults to today for approved/rejected"),
    cancelled_date: z.string().optional().describe("YYYY-MM-DD; defaults to today for cancelled"),
    notes: z.string().optional().describe("Optional notes to overwrite existing notes"),
  },
  async (args) => {
    await ensureLeaveRequestsFileInitialized();
    const rows = await readCsvRecords("leave_requests.csv");

    const request_id = ensureRequestId(args.request_id);
    const idx = rows.findIndex((r) => String(r.request_id ?? "") === request_id);
    if (idx === -1) throw new Error(`request_id not found: ${request_id}`);

    const nextStatus = normalizeStatus(args.status);
    const row = { ...rows[idx] };
    row.status = nextStatus;

    if (nextStatus === "approved" || nextStatus === "rejected") {
      row.approved_by = args.approved_by ?? row.approved_by ?? "";
      row.decision_date = args.decision_date ?? row.decision_date ?? todayIsoDate();
      row.cancelled_date = "";
    } else if (nextStatus === "cancelled") {
      row.cancelled_date = args.cancelled_date ?? row.cancelled_date ?? todayIsoDate();
    }

    if (typeof args.notes === "string") row.notes = args.notes;

    rows[idx] = row;
    await writeCsvRecords("leave_requests.csv", rows, LEAVE_REQUEST_HEADERS);

    return { content: [{ type: "text", text: JSON.stringify({ updated: row }, null, 2) }] };
  }
);

server.tool(
  "leave_list_leave_types",
  "List supported leave types (from leave_types.csv).",
  {
    limit: z.number().int().positive().max(1000).optional(),
  },
  async (args) => {
    const rows = await readCsvRecords("leave_types.csv");
    const out = args.limit ? rows.slice(0, args.limit) : rows;
    return { content: [{ type: "text", text: JSON.stringify({ count: out.length, leave_types: out }, null, 2) }] };
  }
);

server.tool(
  "leave_list_employees",
  "List employees (from employees.csv).",
  {
    employment_status: z.string().optional().describe("Filter, e.g. active"),
    limit: z.number().int().positive().max(2000).optional(),
  },
  async (args) => {
    const rows = await readCsvRecords("employees.csv");
    let out = rows;
    if (args.employment_status) {
      out = out.filter((r) => String(r.employment_status ?? "") === args.employment_status);
    }
    if (args.limit) out = out.slice(0, args.limit);
    return { content: [{ type: "text", text: JSON.stringify({ count: out.length, employees: out }, null, 2) }] };
  }
);

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
}

main().catch((err) => {
  process.stderr.write(String(err?.stack ?? err) + "\n");
  process.exit(1);
});

