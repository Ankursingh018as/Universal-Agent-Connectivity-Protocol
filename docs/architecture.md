# UACP Architecture

> **Universal Agent Connectivity Protocol — System Architecture Reference**

---

## 1. High-Level Architecture

UACP defines a layered architecture that sits between AI agents and existing internet infrastructure:

```
┌─────────────────────────────────────────────────────┐
│                    User / Client                    │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│                    AI Agent                         │
│  (reasoning, planning, task decomposition)          │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│               UACP Protocol Layer                   │
│                                                     │
│  ┌─────────┐ ┌───────────┐ ┌──────┐ ┌───────────┐  │
│  │Identity │ │Capability │ │Task  │ │ Discovery │  │
│  │Layer 1  │ │Layer 2    │ │Layer4│ │ Layer 3   │  │
│  └─────────┘ └───────────┘ └──────┘ └───────────┘  │
│  ┌─────────────────────────────────────────────┐    │
│  │           Trust Layer 5                     │    │
│  └─────────────────────────────────────────────┘    │
└──────────────────────┬──────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────┐
│            Existing Infrastructure                  │
│  REST APIs │ GraphQL │ Databases │ IoT │ MCP Tools  │
└─────────────────────────────────────────────────────┘
```

---

## 2. Protocol Layers

### Layer 1 — Identity

Provides unique, verifiable addressing for every node in the network.

```
uacp://<name>.<type>.<scope>
```

- Uniquely identifies every agent, service, API wrapper, or device
- Validated via regex: `^uacp://[a-z0-9_-]+\.[a-z0-9_-]+\.[a-z0-9_-]+$`
- Phase 5 will add public-key binding for cryptographic identity proofs

### Layer 2 — Capability

Every node declares what it can do via the `/.uacp/meta` endpoint.

```
Node                          Registry / Agent
  │                                │
  │──── GET /.uacp/meta ──────────►│
  │◄─── { id, skills, version } ──│
```

- Machine-readable skill declarations
- Enables automated compatibility checks
- No human documentation required for agent-to-agent interaction

### Layer 3 — Discovery

Nodes register with a registry; agents query the registry by skill.

```
Node A              Registry              Agent B
  │                    │                     │
  │── POST /register ─►│                     │
  │◄── registered ─────│                     │
  │                    │◄── GET /find?skill ─│
  │                    │── matches[] ────────►│
  │◄─────────── POST /uacp/task ────────────│
  │──────────── { result } ─────────────────►│
```

### Layer 4 — Task Execution

Structured request/response for invoking skills on remote nodes.

```
Agent                           Service
  │                                │
  │── POST /uacp/task ────────────►│
  │   { task, input }              │
  │◄── { status, result, error } ──│
```

- Skill name maps directly to handler functions
- Results are always structured JSON
- Errors are returned in-band (not HTTP error codes)

### Layer 5 — Trust

Verification and authentication mechanisms for machine-to-machine communication.

```
Agent                Node              Registry
  │                   │                   │
  │── GET /verify ───►│                   │
  │   ?identity=X     │── lookup(X) ─────►│
  │                   │◄── found/not ─────│
  │◄── { verified } ──│                   │
```

- Phase 1-2: format validation + registry lookup
- Phase 5: cryptographic signatures, domain validation, reputation scoring

---

## 3. Component Architecture

### 3.1 UACP Node (`server/`)

The reference node implements all mandatory UACP endpoints plus an embedded discovery registry.

```
server/
├── main.py              # FastAPI app — all UACP endpoints
├── config.py            # Node identity, skills, and settings
├── models.py            # Pydantic request/response schemas
├── registry.py          # Thread-safe in-memory discovery store
├── requirements.txt     # Python dependencies
└── handlers/
    ├── __init__.py
    └── task_handlers.py # Skill handler functions + dispatch
```

**Request flow:**

```
HTTP Request
    │
    ▼
FastAPI Router
    │
    ├── /.uacp/meta      → config.py (static capability response)
    ├── /uacp/task        → task_handlers.dispatch() → handler function
    ├── /uacp/verify      → config check → registry.contains()
    ├── /uacp/register    → registry.register()
    ├── /uacp/find        → registry.find_by_skill()
    └── /uacp/registry    → registry.list_all()
```

### 3.2 Standalone Registry (`registry/`)

A dedicated discovery service for network-scale deployments.

```
registry/
├── main.py              # FastAPI app — registry endpoints
├── config.py            # Registry identity and settings
├── models.py            # Pydantic schemas with validation
├── store.py             # Async in-memory node store
└── requirements.txt     # Python dependencies
```

**Responsibilities:**

- Accept and store node registrations
- Serve skill-based discovery queries
- Provide registry-backed identity verification
- Return full node metadata (endpoint, skills, version)

### 3.3 Relationship Between Node and Registry

```
┌──────────────┐         POST /uacp/register          ┌────────────────┐
│              │ ────────────────────────────────────►  │                │
│  UACP Node   │                                       │   Registry     │
│  (port 8000) │  ◄──── GET /uacp/find?skill=...       │   (port 9000)  │
│              │         (by other agents)              │                │
└──────────────┘                                       └────────────────┘
       │                                                       │
       │ embedded registry                                     │ global registry
       │ (local discovery)                                     │ (network discovery)
       ▼                                                       ▼
  ┌──────────┐                                          ┌──────────────┐
  │ registry │                                          │    store     │
  │   .py    │                                          │     .py      │
  └──────────┘                                          └──────────────┘
```

- Every node has an **embedded registry** for local discovery
- A **standalone registry** provides global, centralized discovery
- Nodes auto-register with both on startup (if `REGISTRY_URL` is configured)

---

## 4. Data Flow — Complete Agent Interaction

```
                            ┌──────────┐
                      ┌────►│ Registry │
                      │     └────┬─────┘
                      │          │ matches
    ┌─────────┐  find │     ┌────▼─────┐     task      ┌───────────┐
    │  User   │──────►│     │  Agent   │──────────────► │  Service  │
    │         │       │     │          │◄───────────────│           │
    └─────────┘       │     └──────────┘    result      └───────────┘
                      │
              1. "What's the weather in Tokyo?"
              2. Agent queries registry for 'forecast' skill
              3. Registry returns matching service endpoints
              4. Agent sends task to best-matching service
              5. Service executes and returns structured result
              6. Agent delivers answer to user
```

---

## 5. Integration with MCP

UACP and MCP operate at different layers and are complementary:

```
┌───────────────────────────────────────────┐
│                 AI Agent                  │
│                                           │
│  ┌─────────────┐    ┌──────────────────┐  │
│  │   UACP      │    │      MCP         │  │
│  │  Client      │    │   Client         │  │
│  │             │    │                  │  │
│  │ • discover  │    │ • call tools     │  │
│  │ • register  │    │ • read resources │  │
│  │ • dispatch  │    │ • get prompts    │  │
│  │   tasks     │    │                  │  │
│  └──────┬──────┘    └────────┬─────────┘  │
│         │                    │             │
└─────────┼────────────────────┼─────────────┘
          │                    │
          ▼                    ▼
   UACP Services         MCP Tool Servers
   (network-level)       (model-level)
```

| Concern | UACP | MCP |
|---|---|---|
| Scope | Network-wide agent coordination | Model-to-tool integration |
| Discovery | Skill-based registry queries | Static tool definitions |
| Transport | HTTP/HTTPS | stdio / SSE |
| Identity | `uacp://` URI scheme | Server name |

---

## 6. Deployment Topologies

### 6.1 Single Node (Development)

```
[Node + Embedded Registry]  ← single process, port 8000
```

### 6.2 Node + Registry (Standard)

```
[Node :8000] ──registers──► [Registry :9000]
[Node :8001] ──registers──► [Registry :9000]
[Agent]      ──discovers──► [Registry :9000]
             ──tasks──────► [Node :8000 or :8001]
```

### 6.3 Federated (Phase 6 — Future)

```
[Registry A] ◄──sync──► [Registry B]
      │                       │
    Nodes                   Nodes
```

---

## 7. Security Architecture (Current + Planned)

| Layer | Current (Phase 2) | Planned (Phase 5) |
|---|---|---|
| Identity | URI format validation | Public-key binding |
| Verification | Registry lookup | Cryptographic signatures |
| Transport | HTTP | HTTPS mandatory |
| Authorization | None | Token-based access control |
| Rate limiting | None | Per-node throttling |
| Trust | Registry presence | Reputation scoring |

---

## 8. Technology Stack (Reference Implementation)

| Component | Technology |
|---|---|
| Language | Python 3.11+ |
| Web framework | FastAPI |
| Server | Uvicorn (ASGI) |
| Validation | Pydantic v2 |
| HTTP client | httpx (async) |
| Schema format | JSON Schema 2020-12 |
