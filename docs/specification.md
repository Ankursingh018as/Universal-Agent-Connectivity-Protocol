# UACP Protocol Specification v1.0

> **Universal Agent Connectivity Protocol — Formal Specification**
> Version: 1.0 | Status: Draft | Date: March 2026

---

## 1. Introduction

This document defines the formal specification for the Universal Agent Connectivity Protocol (UACP). It describes the mandatory behaviors, endpoint contracts, data schemas, and conformance requirements for any UACP-compatible implementation.

UACP is a network-level protocol enabling AI agents, services, APIs, and devices to discover one another and exchange structured tasks through a standardized interface.

---

## 2. Terminology

| Term | Definition |
|---|---|
| **Node** | Any UACP-compatible entity (agent, service, API wrapper, device) |
| **Skill** | A named capability a node can execute (e.g., `forecast`, `translate`) |
| **Identity URI** | A unique address for a node in the format `uacp://<name>.<type>.<scope>` |
| **Registry** | A service that indexes nodes and supports skill-based discovery |
| **Task** | A structured request from one node to another, targeting a specific skill |

---

## 3. Identity URI Format

Every UACP node MUST have a unique identity URI.

### 3.1 Format

```
uacp://<name>.<type>.<scope>
```

### 3.2 Rules

- **Scheme** MUST be `uacp://`
- **Name** — lowercase alphanumeric, hyphens, and underscores (`[a-z0-9_-]+`)
- **Type** — one of: `service`, `agent`, `api`, `device`, `registry`
- **Scope** — deployment context (e.g., `local`, `network`, `001`, `prod`)

### 3.3 Regex

```
^uacp://[a-z0-9_-]+\.[a-z0-9_-]+\.[a-z0-9_-]+$
```

### 3.4 Examples

```
uacp://weather.service.001
uacp://jarvis.agent.local
uacp://registry.service.prod
```

---

## 4. Skill Naming

Skills represent discrete capabilities exposed by a node.

### 4.1 Rules

- Lowercase alphanumeric and underscores only: `^[a-z0-9_]+$`
- Each skill name MUST be unique within a node's skill list
- A node MUST declare at least one skill

### 4.2 Examples

```
forecast
temperature_lookup
translate_text
echo
```

---

## 5. Mandatory Endpoints

Every UACP-compatible node MUST implement the following endpoints.

### 5.1 Capability — `GET /.uacp/meta`

Returns the node's identity and declared capabilities.

**Response Schema:**

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string | Yes | UACP identity URI |
| `skills` | string[] | Yes | Declared skill identifiers |
| `version` | string | Yes | Protocol version (e.g., `"1.0"`) |
| `protocol` | string | Yes | MUST be `"uacp"` |

**Example Response:**

```json
{
  "id": "uacp://weather.service.001",
  "skills": ["forecast", "temperature_lookup"],
  "version": "1.0",
  "protocol": "uacp"
}
```

**Status Codes:**

| Code | Meaning |
|---|---|
| 200 | Success |

---

### 5.2 Task Execution — `POST /uacp/task`

Submits a task for execution by the node.

**Request Schema:**

| Field | Type | Required | Description |
|---|---|---|---|
| `task` | string | Yes | Skill name to execute |
| `input` | object | Yes | Key-value input parameters |

**Response Schema:**

| Field | Type | Required | Description |
|---|---|---|---|
| `status` | string | Yes | One of: `"success"`, `"error"`, `"pending"` |
| `result` | object | Yes | Task output (empty `{}` on error) |
| `error` | string\|null | No | Error message when `status` is `"error"` |

**Example Request:**

```json
{
  "task": "forecast",
  "input": { "city": "Tokyo" }
}
```

**Example Response:**

```json
{
  "status": "success",
  "result": { "temperature": "22C", "condition": "clear" },
  "error": null
}
```

**Status Codes:**

| Code | Meaning |
|---|---|
| 200 | Task processed (check `status` field for outcome) |

---

### 5.3 Identity Verification — `GET /uacp/verify`

Verifies whether a UACP identity URI is valid and recognized.

**Query Parameters:**

| Param | Type | Required | Description |
|---|---|---|---|
| `identity` | string | Yes | UACP identity URI to verify |

**Response Schema:**

| Field | Type | Required | Description |
|---|---|---|---|
| `verified` | boolean | Yes | Whether the identity is recognized |
| `identity` | string | Yes | The identity URI that was checked |
| `timestamp` | string | Yes | ISO 8601 timestamp of verification |
| `message` | string | Yes | Human-readable result detail |

**Example:**

```
GET /uacp/verify?identity=uacp://weather.service.001
```

```json
{
  "verified": true,
  "identity": "uacp://weather.service.001",
  "timestamp": "2026-03-07T10:00:00Z",
  "message": "Identity found in discovery registry."
}
```

---

## 6. Discovery Endpoints

Discovery endpoints enable skill-based lookup of registered nodes.

### 6.1 Register — `POST /uacp/register`

Registers a node in the discovery registry.

**Request Schema:**

| Field | Type | Required | Description |
|---|---|---|---|
| `id` | string | Yes | UACP identity URI |
| `skills` | string[] | Yes | Skills offered |
| `version` | string | No | Protocol version (default: `"1.0"`) |
| `endpoint` | string | Yes | Base URL of the node |

**Response Schema:**

| Field | Type | Required | Description |
|---|---|---|---|
| `registered` | boolean | Yes | Whether registration succeeded |
| `id` | string | Yes | The registered identity URI |
| `message` | string | Yes | Result detail |

---

### 6.2 Unregister — `DELETE /uacp/register`

Removes a node from the registry.

**Query Parameters:**

| Param | Type | Required |
|---|---|---|
| `identity` | string | Yes |

---

### 6.3 Find by Skill — `GET /uacp/find`

Returns all nodes that declare a given skill.

**Query Parameters:**

| Param | Type | Required |
|---|---|---|
| `skill` | string | Yes |

**Response Schema:**

| Field | Type | Description |
|---|---|---|
| `skill` | string | The queried skill name |
| `matches` | RegistryEntry[] | Matching nodes |

---

### 6.4 List All — `GET /uacp/registry`

Returns every node in the registry.

**Response Schema:**

| Field | Type | Description |
|---|---|---|
| `count` | integer | Number of registered nodes |
| `nodes` | RegistryEntry[] | All node entries |

---

### 6.5 RegistryEntry Schema

| Field | Type | Description |
|---|---|---|
| `id` | string | UACP identity URI |
| `skills` | string[] | Skills offered |
| `version` | string | Protocol version |
| `endpoint` | string | Base URL |
| `registered_at` | string | ISO 8601 registration timestamp |

---

## 7. Transport

- UACP operates over **HTTP/HTTPS**
- Content type MUST be `application/json`
- All timestamps MUST be **ISO 8601 UTC** (e.g., `2026-03-07T10:00:00Z`)
- Endpoints MUST return appropriate HTTP status codes

---

## 8. Conformance Levels

| Level | Requirements |
|---|---|
| **UACP Basic** | Implements `/.uacp/meta`, `/uacp/task`, `/uacp/verify` |
| **UACP Discovery** | Basic + `/uacp/register`, `/uacp/find`, `/uacp/registry` |
| **UACP Full** | Discovery + cryptographic trust (Phase 5) |

A node advertising `"protocol": "uacp"` MUST implement at minimum the **UACP Basic** level.

---

## 9. Error Handling

- Task errors MUST be returned with `"status": "error"` and an `"error"` message — not HTTP error codes
- Discovery and verification endpoints MAY use HTTP 4xx/5xx for malformed requests
- Unknown skills MUST return a response listing available skills

---

## 10. Security Considerations

- HTTPS SHOULD be used in production deployments
- Identity URIs SHOULD be validated against the regex pattern before processing
- Phase 5 will introduce cryptographic request signing and verification
- Nodes SHOULD rate-limit registration and task endpoints to prevent abuse

---

## 11. Extensibility

- The `input` and `result` objects in task requests/responses are intentionally open-ended
- Nodes MAY include additional metadata fields beyond the required schema
- Future phases will add fields for authentication tokens, routing hints, and priority

---

## 12. JSON Schemas

Formal JSON Schema definitions are available in the `spec/` directory:

- `capability.schema.json` — `/.uacp/meta` response
- `task.schema.json` — `/uacp/task` request and response
- `verify.schema.json` — `/uacp/verify` response
- `discovery.schema.json` — Discovery endpoint schemas

---

## 13. Version History

| Version | Date | Changes |
|---|---|---|
| 1.0 | March 2026 | Initial specification — Layers 1-5, Phase 1-2 endpoints |
