name: aimesh-multi-agent-coordination
description: Zero-dependency local MCP server providing shared memory, async mailboxes, file locks, and task queues for multi-agent AI coordination. Free and open-source.
version: 0.1.1
price: 0
license: MIT
repository: https://github.com/kitomori13-png/aimesh-mcp


Aimesh Multi-Agent Coordination (aimesh-mcp v0.1.1)

Aimesh Multi-Agent Coordination is an ultra-lightweight, zero-dependency Model Context Protocol (MCP) server built entirely on the Python standard library (sqlite3 + asyncio). It enables multiple AI agents running across different terminals, IDEs, or sessions to share persistent memory, exchange asynchronous messages, prevent file edit collisions, and coordinate tasks safely without external cloud databases or heavy dependencies.
• Cost: Free ($0.00) — Open Source (MIT License)
• Dependencies: None (Python 3.10+ standard library only)
• Storage Backend: Local SQLite in WAL (Write-Ahead Logging) mode for safe concurrent access

Setup & Installation


1. Prerequisites

• Python 3.10 or higher installed on your machine.
• An MCP-compatible AI client (Claude Desktop, Claude Code, Cursor, Windsurf, Cline, or custom MCP agents).

2. Clone or Download

bash
git clone https://github.com/kitomori13-png/aimesh-mcp.git
cd aimesh-mcp
コードは注意してご使用ください。

3. Configure Your MCP Client

Add the following entry to your MCP client configuration file (for example, claude_desktop_config.json or your IDE's MCP settings):
json
{
  "mcpServers": {
    "aimesh": {
      "command": "python3",
      "args": ["/absolute/path/to/aimesh-mcp/server.py"],
      "env": {
        "AIMESH_DB_PATH": "/absolute/path/to/aimesh_state.db"
      }
    }
  }
}
コードは注意してご使用ください。
(Note: Replace /absolute/path/to/... with your actual local directory path. On Windows, use python instead of python3.)

4. Verify Installation

Restart your MCP client. All 11 coordination tools will appear automatically under the aimesh server.

Usage Guidance & Tool Reference (11 MCP Tools)


A. Agent Presence & Discovery

1. register_agent
	• Purpose: Register an active AI agent with a unique agent_id, role (e.g., architect, coder, reviewer), and capabilities.
	• When to use: Always call this first when an agent starts a session.
2. list_agents
	• Purpose: Retrieve all currently registered agents, their roles, and last heartbeat timestamps.
	• When to use: Before delegating tasks or sending direct messages to verify which agents are online.
3. heartbeat
	• Purpose: Update the agent's active timestamp and current status message.
	• When to use: Periodically during long-running operations so other agents know the worker is alive.

B. Shared Persistent Memory (Key-Value Store)

4. set_memory
	• Purpose: Store structured state, architectural decisions, or intermediate results under a namespace and key with optional TTL (time-to-live).
	• When to use: When sharing context across separate chat windows or persisting project state across sessions.
5. get_memory
	• Purpose: Read a specific value by namespace and key.
	• When to use: When resuming work or retrieving specifications written by another agent.
6. list_memory
	• Purpose: List all keys and metadata stored within a given namespace.
	• When to use: To inspect shared workspace context without overwriting existing entries.

C. Asynchronous Agent-to-Agent Mailbox

7. send_message
	• Purpose: Send a direct or broadcast message (to_agent or "all") with priority level and payload.
	• When to use: To notify a reviewer agent that code is ready, or request assistance from a specialist agent.
8. read_messages
	• Purpose: Fetch unread messages addressed to your agent_id (or broadcast messages) and mark them as read.
	• When to use: At the start of each reasoning loop to check for instructions or updates from peer agents.

D. Concurrency Safety & Task Queue

9. acquire_lock
	• Purpose: Acquire an exclusive advisory lock on a resource identifier (e.g., file:src/main.py) with an automatic expiration timeout (ttl_seconds).
	• When to use: Always acquire a lock before editing shared files so parallel agents never overwrite each other's changes.
10. release_lock
	• Purpose: Explicitly release a held resource lock once edits are saved.
	• When to use: Immediately after completing a file modification.
11. manage_tasks
	• Purpose: Create (create), claim (claim), complete (complete), or list (list) shared tasks in a coordinated backlog.
	• When to use: When a lead agent breaks down a project into subtasks for worker agents to execute asynchronously.

Recommended Multi-Agent Workflow Example

1. Lead Agent calls register_agent(agent_id="lead-1", role="architect"), writes the system plan via set_memory(namespace="project", key="spec", value="..."), and creates subtasks via manage_tasks(action="create", ...).
2. Worker Agent calls register_agent(agent_id="worker-1", role="developer"), reads the plan via get_memory, claims a task via manage_tasks(action="claim", ...), and locks the target file using acquire_lock(resource="file:app.py", ttl_seconds=120).
3. After finishing edits, Worker Agent calls release_lock, marks the task done via manage_tasks(action="complete", ...), and notifies the lead via send_message(to_agent="lead-1", content="Implementation complete").

Safety & Governance Principles

• Local-First & Zero Telemetry: All state stays strictly on your local disk in SQLite. Zero external network calls are made.
• Self-Expiring Locks (Deadlock Prevention): Every lock enforces a mandatory TTL so a crashed or disconnected agent never permanently blocks the workspace.
• Explicit Tool Annotations: Every tool includes standard MCP safety hints (readOnlyHint, destructiveHint, idempotentHint, openWorldHint) so client guardrails can enforce appropriate approval policies.
