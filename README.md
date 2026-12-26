# aimesh-mcp v0.1.1
[![M8ven Score](https://m8ven.ai/badge/mcp/kitomori13-png-aimesh-mcp-quxs3n?v=4f52a1a530d82f80c643259838ee05f2)](https://m8ven.ai/mcp/kitomori13-png-aimesh-mcp-quxs3n?s=readme)
A zero-dependency MCP (Model Context Protocol) server that gives AI agents three things they need to work together across sessions:

1. **Persistent memory**: a namespaced, versioned key-value store.
2. **Agent-to-agent messages**: direct messages and broadcasts, with per-agent read tracking.
3. **Handoffs**: structured work packages that move through `open -> claimed -> done`.

It uses only the Python standard library (Python 3.9 or newer). There is nothing to install besides the package itself. Data is stored in a single JSON file with atomic writes.

## Quick start

```bash
cd aimesh-mcp
PYTHONPATH=src python3 -m aimesh_mcp          # runs the stdio server
# or, after `pip install .`:
aimesh-mcp
```

### Client configuration (Claude Desktop style)

```json
{
  "mcpServers": {
    "aimesh": {
      "command": "python3",
      "args": ["-m", "aimesh_mcp"],
      "env": {
        "PYTHONPATH": "/absolute/path/to/aimesh-mcp/src",
        "AIMESH_DATA_DIR": "/absolute/path/to/data"
      }
    }
  }
}
```

`AIMESH_DATA_DIR` defaults to `~/.aimesh-mcp`. Several agents that share the same directory, through one server process, share the same memory, inbox and handoffs.

## Tools

| Tool | Purpose |
|---|---|
| `memory_set` | Upsert a value under `namespace/key`. Any JSON value, optional tags, auto-incrementing `version`. |
| `memory_get` | Fetch a record, or `null` if absent. |
| `memory_delete` | Delete a record. |
| `memory_search` | Case-insensitive substring search over key, value and tags. Filter by `namespace` or `tag`. Newest first. |
| `message_send` | Send from one agent to another (`to` = agent name), or broadcast with `to` = `*`. |
| `message_inbox` | List messages for an agent, including broadcasts. Unread only by default. |
| `message_ack` | Mark messages as read for one agent. Broadcast read state is tracked per agent. |
| `handoff_create` | Create a package with `title`, `context`, `next_steps` and `artifacts`. Omit `to` to let any agent claim it. |
| `handoff_list` | List handoffs visible to an agent, optionally filtered by `status`. |
| `handoff_claim` | Claim an open handoff. Fails if it is already claimed or addressed to someone else. |
| `handoff_complete` | Finish a handoff you claimed and attach a `result`. |

Tool failures such as validation errors are returned as MCP results with `isError: true`. Protocol errors use JSON-RPC error codes.

## Protocol

- Transport: stdio, newline-delimited JSON-RPC 2.0.
- Methods: `initialize`, `ping`, `tools/list`, `tools/call`. Notifications are accepted and get no reply. JSON-RPC batches are supported.
- Protocol versions negotiated: `2025-06-18`, `2025-03-26`, `2024-11-05`.

## Tests

```bash
python3 -m unittest discover -s test -v
```

The suite has 20 tests. They cover the store, the JSON-RPC handler, and a real subprocess stdio round trip.

## Agensi.io Skill Package

This project includes an `agensi-skill/` directory for listing on [Agensi.io](https://agensi.io) as a free skill. The package contains:

- **SKILL.md**: Skill metadata and CLI usage examples
- **LISTING_GUIDE.md**: Step-by-step guide (English & Japanese) for listing on Agensi.io at $0

To list: ZIP the `agensi-skill/`, `src/`, `test/`, `README.md`, and `LICENSE` files, then submit to Agensi.io with price set to $0.

## Limits and honest notes

- Designed for a small number of cooperating agents on one machine. The whole dataset is held in memory and rewritten on each mutation, so it is not meant for very large data.
- The lock is in-process only. Run one server process per data directory. Concurrent separate processes on the same directory are not safe in v0.1.0.
- No authentication. Agent names are trusted labels, not identities. Do not expose it to untrusted callers.
- A corrupt data file is renamed to `aimesh.json.corrupt-<timestamp>` and the server starts empty. It is not repaired.
- Search is plain substring matching, not semantic.

## License

MIT


## AI-Native Discovery & Mesh Topology
- **LLM Index:** [`llms.txt`](llms.txt) | [`llms-full.txt`](llms-full.txt)
- **Machine Manifest:** [`aimesh-manifest.json`](aimesh-manifest.json)
- **Mesh Hub:** https://github.com/kitomori13-png/aimesh-mcp
