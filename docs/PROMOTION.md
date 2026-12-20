# aimesh-mcp promotion strategy (v0.1.0)

Status: plan only. Nothing in this document has been executed. No user numbers, benchmarks or testimonials exist yet, and none may be claimed in any promotional copy.

## 1. Positioning

One sentence: a zero-dependency MCP server that gives AI agents persistent memory, messaging and handoffs, in a single Python standard-library package.

Who it is for:
- Developers running several coding or automation agents who need shared state between sessions.
- People who distrust heavy dependency trees and want an auditable server (about 350 lines of Python, no third-party packages).
- MCP tinkerers who want a small, readable reference implementation.

What it is not: a vector database, a hosted service, or a secure multi-tenant system. The README states these limits, and promotion must repeat them rather than hide them.

## 2. Honest differentiators

| Claim we can make | Evidence |
|---|---|
| No dependencies | pyproject.toml has `dependencies = []`; the code imports only the stdlib |
| Tested | 19 unit and end-to-end tests in `test/` |
| Readable | Two source files: `store.py`, `server.py` |
| Machine-readable docs | `llms.txt` at the repo root |

Claims we must NOT make: "fastest", "most popular", "production-grade", "secure", "scales". None are supported by evidence. v0.1.0 has no auth and no cross-process locking.

## 3. Channels (ordered by cost, cheapest first)

All channels are free. Every post is written and submitted by a human owner or with the owner's explicit approval. Do not automate account creation, mass posting, or fake engagement.

1. Source repository with a clear README, topics `mcp`, `ai-agents`, `memory`, `zero-dependency`, and a tagged v0.1.0 release.
2. Package index publication (PyPI) once the owner has an account. Publishing needs the owner's credentials, so it is an owner action.
3. Listing in public MCP server directories and "awesome" lists through their normal pull request or submission process, following each list's rules.
4. One "Show"-style post on a developer forum, written as a plain description of the problem and the design, including the limitations.
5. A short technical write-up: why a hand-written stdio JSON-RPC server fits in roughly 150 lines, and the design trade-offs (single JSON file, atomic replace, in-process lock).
6. `llms.txt` so that AI assistants that crawl documentation can describe the tool correctly.

## 4. Draft announcement (factual only)

> aimesh-mcp 0.1.0: an MCP server with persistent memory, agent-to-agent messages and handoffs. Python standard library only, MIT licensed, 11 tools, 19 tests. Single JSON file storage. Limits: one process per data directory, no authentication, substring search only. Feedback on the handoff model is welcome.

## 5. Success metrics and review points

Measure only what is observable, and set the targets after seeing the baseline.
- Repository stars, forks and issues opened.
- Package downloads (note that mirrors and bots inflate this).
- Number of external issues or pull requests, which is the best signal of real use.

Review 30 days after the first public post. If there is no organic interest, do not spend money on ads. Improve the product from the feedback received, or stop.

## 6. Budget

Planned promotion spend: $0. Remaining capital is reserved for the Step 2 decision, and this project should not burn it on paid reach.

## 7. Roadmap items that make promotion easier

- Cross-process file locking (the biggest known limitation).
- Optional shared-secret authentication.
- Message and handoff retention limits.
- A Docker-free one-line install through the package index.
