name: aimesh-multi-agent-coordination
description: Zero-dependency local MCP server providing shared memory, async mailboxes, advisory resource locks, and task handoffs for multi-agent AI coordination. Free and open-source.
version: 0.1.3
price: 0
license: MIT
repository: https://github.com/kitomori13-png/aimesh-mcp


# Aimesh Multi-Agent Coordination (aimesh-mcp v0.1.3)

Aimesh Multi-Agent Coordination is an ultra-lightweight, zero-dependency Model Context Protocol (MCP) server built entirely on the Python standard library. It enables multiple AI agents running across different terminals, IDEs, or sessions to share persistent memory, exchange asynchronous messages, prevent file-edit collisions via advisory locks, and coordinate tasks safely — without external databases or heavy dependencies.

- **Cost:** Free ($0.00) — Open Source (MIT License)
- **Dependencies:** None (Python 3.10+ standard library only)
- **Storage Backend:** Local JSON file with atomic `os.replace` writes; in-process `threading.RLock` guarantees all read-then-write operations are race-free within a single server process.

---

## Setup & Installation

### 1. Prerequisites
- Python 3.10 or higher.
- An MCP-compatible AI client (Claude Desktop, Claude Code, Cursor, Windsurf, Cline, or any custom MCP agent).

### 2. Clone or Download
```bash
git clone https://github.com/kitomori13-png/aimesh-mcp.git
cd aimesh-mcp
```

### 3. Configure Your MCP Client
Add the following entry to your MCP client configuration file (e.g. `claude_desktop_config.json`):
```json
{
  "mcpServers": {
    "aimesh": {
      "command": "python3",
      "args": ["-m", "aimesh_mcp"],
      "env": {
        "AIMESH_DATA_DIR": "/absolute/path/to/data/directory"
      }
    }
  }
}
```
Replace `/absolute/path/to/data/directory` with your actual local path. On Windows use `python` instead of `python3`.

### 4. Verify Installation
Restart your MCP client. All 17 coordination tools will appear automatically under the `aimesh` server.

---

## Tool Reference (17 MCP Tools)

### A. Shared Persistent Memory

| Tool | Description |
|---|---|
| `memory_set` | Upsert a value under `namespace/key`. Versioned. Any JSON value. **Blocked under SAFE_HALT.** |
| `memory_get` | Fetch a record by `namespace/key`. Returns `null` if absent. Read-only. |
| `memory_delete` | Delete a memory record. **Blocked under SAFE_HALT.** |
| `memory_search` | Substring search over keys, values, and tags. Newest first. Read-only. |

### B. Asynchronous Agent-to-Agent Mailbox

| Tool | Description |
|---|---|
| `message_send` | Send a message to a named agent or broadcast (`to=*`). **Blocked under SAFE_HALT.** |
| `message_inbox` | List messages for an agent. Unread-only by default. Read-only. |
| `message_ack` | Mark messages as read. **Blocked under SAFE_HALT** (mutates `read_by` state). |

### C. Task Handoffs

| Tool | Description |
|---|---|
| `handoff_create` | Create a handoff package (context, next steps, artifacts). **Blocked under SAFE_HALT.** |
| `handoff_list` | List handoffs visible to an agent, filtered by status. Read-only. |
| `handoff_claim` | Claim an open handoff. **Blocked under SAFE_HALT.** |
| `handoff_complete` | Complete a claimed handoff with a result. **Blocked under SAFE_HALT.** |

### D. Advisory Resource Locks (Concurrency Safety)

| Tool | Description |
|---|---|
| `acquire_lock` | Atomically acquire an exclusive advisory lock on a resource ID (e.g. `file:src/main.py`) with a TTL. Returns `{acquired: true}` or `{acquired: false, holder: ...}`. **Blocked under SAFE_HALT.** |
| `release_lock` | Explicitly release a lock you hold. **Blocked under SAFE_HALT** (mutates lock state; releasing locks during a safety freeze could allow other agents to proceed unsafely). |
| `list_locks` | List all current advisory locks. Read-only. |

### E. Safety Interlock (SAFE_HALT)

| Tool | Description |
|---|---|
| `set_system_halt` | Activate the SAFE_HALT interlock, immediately blocking **all** state-mutating operations. |
| `reset_system_halt` | **Only mutating operation exempt from SAFE_HALT.** Deactivates the interlock and restores normal operation. Use for administrative recovery only. |
| `get_system_halt` | Read current SAFE_HALT state. Read-only. |

---

## Atomic Locking Guarantee

`acquire_lock` performs its existence check and state write inside a single `threading.RLock` critical section. This means:

- No two callers can both pass the "is the resource free?" check concurrently.
- The lock is granted to exactly **one** winner even under concurrent multi-threaded calls.
- TTL-expired locks are automatically overridable by any new caller.
- Re-acquisition by the same `holder` is allowed (renewal).

---

## SAFE_HALT Interlock Scope (v0.1.3)

When `set_system_halt` is called, the following operations are **blocked** (raise an error):

- `memory_set`, `memory_delete`
- `message_send`, `message_ack` *(mutates `read_by` state)*
- `handoff_create`, `handoff_claim`, `handoff_complete`
- `acquire_lock`
- `release_lock` *(mutates lock state; releasing locks during a freeze could allow unsafe concurrent access)*

The following are **allowed** while SAFE_HALT is active:

- All read-only tools: `memory_get`, `memory_search`, `message_inbox`, `handoff_list`, `list_locks`, `get_system_halt`
- `reset_system_halt` — the sole administrative recovery path; it is the only state-mutating operation exempt from the halt block.

---

## Recommended Multi-Agent Workflow

1. **Lead Agent** writes a plan via `memory_set(namespace="project", key="spec", value="...")` and creates handoffs via `handoff_create(...)`.
2. **Worker Agent** reads the plan via `memory_get`, claims a handoff via `handoff_claim(...)`, acquires a file lock with `acquire_lock(resource="file:app.py", ttl_seconds=120)`.
3. After edits, Worker calls `release_lock(...)`, completes via `handoff_complete(...)`, and notifies via `message_send(to="lead-1", body="Done")`.
4. Lead acknowledges with `message_ack(...)`.

---

## Safety & Governance Principles

- **Local-First & Zero Telemetry:** All state stays on local disk. Zero external network calls.
- **Self-Expiring Locks (Deadlock Prevention):** Every advisory lock has a mandatory TTL; a crashed agent never permanently blocks the workspace.
- **Atomic Lock Acquisition:** `acquire_lock` is race-free: check and write happen in one uninterruptible critical section.
- **Full SAFE_HALT Coverage:** All state-mutating operations — including `release_lock` and `message_ack` — are blocked under SAFE_HALT. Only read-only tools and `reset_system_halt` (the recovery path) are exempt.
- **Explicit Tool Annotations:** Every tool carries MCP safety hints (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`) for client guardrail enforcement.