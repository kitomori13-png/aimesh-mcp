---
name: aimesh-multi-agent-coordination
description: Zero-dependency MCP server for persistent agent memory, inter-agent messaging, and structured handoffs. Enables AI agents to coordinate work across sessions using only Python stdlib.
tags:
  - mcp
  - multi-agent
  - coordination
  - memory
  - messaging
  - handoffs
---

# AIMesh Multi-Agent Coordination Skill

A zero-dependency MCP (Model Context Protocol) server that gives AI agents persistent memory, agent-to-agent messaging, and structured handoff workflows.

## CLI Usage

### Start the MCP server

```bash
# Using PYTHONPATH
cd aimesh-mcp
PYTHONPATH=src python3 -m aimesh_mcp

# After pip install
aimesh-mcp
```

### Configure data directory

```bash
AIMESH_DATA_DIR=/path/to/data aimesh-mcp
```

Defaults to `~/.aimesh-mcp`.

### Run tests

```bash
python3 -m unittest discover -s test -v
```

## Key Features

- **Persistent Memory**: Namespaced, versioned key-value store with tagging and search
- **Agent Messaging**: Direct messages and broadcasts with per-agent read tracking
- **Handoffs**: Structured work packages (`open → claimed → done`)
- **Zero Dependencies**: Python 3.9+ stdlib only
- **Atomic Writes**: Single JSON file with safe concurrent access
