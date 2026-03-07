# UACP: Universal Agent Connectivity Protocol

### A Protocol for Standardized Machine-to-Machine Communication Between AI Agents

---

**Authors:** Ankur Singh
**Date:** March 2026
**Version:** 1.0
**Status:** Draft

---

## Abstract

The rapid proliferation of AI agents — autonomous software entities capable of reasoning, planning, and executing complex tasks — has exposed a critical gap in internet infrastructure: there is no standard protocol for agents to discover, communicate with, and coordinate across one another or existing services. Current systems rely on bespoke integrations, hardcoded API bindings, and human-mediated configuration.

This paper introduces the **Universal Agent Connectivity Protocol (UACP)**, an open protocol that defines a universal interoperability layer for machine-to-machine communication. UACP provides standardized mechanisms for identity, capability declaration, service discovery, task execution, and trust verification — enabling the emergence of an Internet of AI Agents.

---

## 1. Introduction

The modern internet hosts millions of services exposed through APIs and web protocols. Search engines, payment gateways, cloud platforms, databases, and IoT devices all communicate through well-established standards — HTTP, REST, GraphQL, WebSocket. These protocols were designed for human developers building integrations between known systems.

In parallel, a new class of software entities has emerged: AI agents. Unlike traditional software, agents possess the ability to reason about goals, decompose tasks, and autonomously decide which tools and services to invoke. Large language models (LLMs) serve as the cognitive engine, while tool-use frameworks (such as the Model Context Protocol) provide structured access to external capabilities.

However, agent systems today face four fundamental limitations:

1. **No agent discoverability.** There is no mechanism for an agent to locate other agents or services on the network based on what they can do.

2. **Incompatible frameworks.** Agent systems from different vendors (LangChain, AutoGen, CrewAI, custom implementations) use conflicting communication formats and have no interoperability.

3. **Human-centric APIs.** Existing services are designed for human developers to integrate manually. They require documentation reading, API key configuration, and hardcoded endpoint URLs.

4. **No capability description standard.** There is no universal, machine-readable format for a service to declare what it can do in a way that another machine can understand and act upon.

UACP addresses these limitations by defining a protocol layer purpose-built for autonomous machine-to-machine interaction.

---

## 2. Design Principles

UACP is guided by the following design principles:

### 2.1 Simplicity

The protocol uses standard HTTP transport and JSON payloads. Any system that can make HTTP requests can participate in the UACP network. There are no custom binary formats, proprietary transports, or complex handshakes.

### 2.2 Discoverability

Every UACP node declares its capabilities through a structured, machine-readable endpoint. Registries index these declarations and serve discovery queries. An agent can find a service by describing what it needs, not by knowing a specific URL.

### 2.3 Composability

UACP does not replace existing infrastructure. It wraps existing APIs, services, and tools with a thin compatibility layer. A REST API becomes UACP-compatible by adding a single metadata endpoint and registering with a discovery service.

### 2.4 Decentralization

While the reference implementation uses a centralized registry for simplicity, the protocol is designed for eventual decentralization. Multiple registries can federate, and nodes can participate in peer-to-peer discovery.

### 2.5 Trust by Design

Machine-to-machine communication at scale requires robust trust. UACP incorporates identity verification from the earliest phase and is designed to support cryptographic authentication, reputation scoring, and domain validation in later phases.

---

## 3. Protocol Architecture

UACP defines five fundamental layers, each addressing a distinct aspect of agent interoperability.

### 3.1 Layer 1 — Identity

Every UACP-compatible node is assigned a unique identity URI:

```
uacp://<name>.<type>.<scope>
```

The identity URI serves as an unambiguous address across the network. The URI scheme (`uacp://`) distinguishes UACP identities from web URLs, and the structured format encodes semantic information about the node's name, type (service, agent, device, registry), and deployment scope.

Identity URIs are validated against a strict regex pattern and, in future phases, can be bound to public keys for cryptographic verification.

### 3.2 Layer 2 — Capability

Each node exposes a `/.uacp/meta` endpoint that returns a structured declaration of its identity and skills. This is the machine-readable equivalent of API documentation — but designed for consumption by other machines, not humans.

A capability declaration includes:
- The node's identity URI
- A list of skill identifiers the node can execute
- The protocol version
- The protocol identifier (`"uacp"`)

This enables an agent to programmatically determine whether a discovered node can perform a required operation, without parsing documentation or making test calls.

### 3.3 Layer 3 — Discovery

Discovery is the mechanism by which agents locate services and other agents based on capability. UACP defines a registry model where:

1. **Nodes register** by posting their identity, skills, version, and reachable endpoint to a registry.
2. **Agents query** the registry with a skill name and receive a list of matching nodes.
3. **Registries index** nodes and support efficient skill-based lookup.

The discovery layer transforms the internet from a network where you must know exactly what you're looking for (specific URLs) into one where you can describe what you need (skill names) and be connected to appropriate providers.

### 3.4 Layer 4 — Task Execution

Once an agent has discovered a suitable node, it communicates through a standardized task interface:

- **Request:** A JSON object containing the skill name and input parameters
- **Response:** A JSON object containing the execution status, result data, and any error information

This abstraction decouples the agent from the implementation details of the service. The agent doesn't need to know whether the backing service is a REST API, a database query, a machine learning model, or a physical device — it simply submits a task and receives a structured result.

### 3.5 Layer 5 — Trust

The trust layer provides mechanisms for verifying the identity and reliability of nodes. In the current implementation, trust is established through:

- **Format validation:** Identity URIs must conform to the UACP scheme
- **Registry verification:** A node is considered verified if it appears in a trusted registry

Future phases will extend trust with cryptographic signatures (requests signed with private keys), domain ownership validation, and reputation scoring based on reliability metrics.

---

## 4. Relationship to Existing Protocols

### 4.1 HTTP and REST APIs

UACP is built on HTTP and does not replace REST APIs. Instead, it adds a standardized discovery and interaction layer on top of existing HTTP services. Any REST API can become UACP-compatible by:

1. Adding a `/.uacp/meta` endpoint that declares its capabilities
2. Wrapping its functionality behind a `/uacp/task` handler
3. Registering with a UACP discovery service

This approach preserves existing infrastructure investments while enabling autonomous agent interaction.

### 4.2 Model Context Protocol (MCP)

MCP, developed by Anthropic, provides a standardized way for language models to interact with external tools and data sources. UACP and MCP operate at different layers and are complementary:

| Concern | MCP | UACP |
|---|---|---|
| Layer | Model-to-tool | Agent-to-agent / agent-to-service |
| Transport | stdio / SSE | HTTP/HTTPS |
| Discovery | Static tool definitions | Dynamic skill-based registry |
| Scope | Single model session | Network-wide coordination |

In a combined architecture, an agent uses UACP to discover and route to services across the network, and MCP to integrate with local tools within a single session. UACP handles the "where" and "who"; MCP handles the "how."

### 4.3 Agent-to-Agent Protocols

Several emerging protocols address agent communication (e.g., Google's Agent-to-Agent protocol). UACP differentiates itself through:

- **Transport simplicity:** Pure HTTP/JSON with no custom transports
- **Backward compatibility:** Wraps existing APIs without requiring rewrites
- **Registry-first discovery:** Skill-based lookup rather than predefined agent graphs
- **Minimal mandatory surface:** Only three endpoints required for basic compliance

---

## 5. Reference Implementation

### 5.1 UACP Node

The reference node is implemented in Python using FastAPI and provides:

- All three mandatory endpoints (meta, task, verify)
- An embedded in-memory discovery registry
- Four discovery endpoints (register, unregister, find, list)
- Auto-registration on startup
- Extensible skill handler system

### 5.2 Standalone Registry

A dedicated registry service provides network-scale discovery:

- Async in-memory node store
- Skill-based discovery with input validation
- Registry-backed identity verification
- Independent deployment on a separate port

### 5.3 Node-Registry Integration

Nodes can be configured to auto-register with an external registry on startup via an asynchronous HTTP call. This enables a deployment model where multiple nodes register with a central registry, and agents discover them through skill queries.

---

## 6. Example Scenario

Consider a user who asks an AI agent: *"Find the best hotels in Jaipur and check tomorrow's weather."*

Without UACP, the agent would need hardcoded integrations with specific hotel and weather APIs, complete with authentication configuration, endpoint URLs, and response parsing logic.

With UACP:

1. The agent queries the UACP registry: `GET /uacp/find?skill=hotel_search`
2. The registry returns matching nodes with their endpoints
3. The agent queries again: `GET /uacp/find?skill=forecast`
4. The agent dispatches tasks to both services in parallel
5. Both services return structured results
6. The agent aggregates the results and responds to the user

No hardcoded URLs. No manual integration. The agent discovers and uses services dynamically based on what they can do.

---

## 7. Roadmap

| Phase | Description | Status |
|---|---|---|
| Phase 1 | Protocol Draft — identity, capability, task, verify | Complete |
| Phase 2 | Reference Registry Implementation — discovery, registration | Complete |
| Phase 3 | Sample Agent Integration — autonomous agent using UACP | Planned |
| Phase 4 | Multi-Agent Collaboration Demo — coordinated multi-agent tasks | Planned |
| Phase 5 | Security and Trust Framework — cryptographic identity, signatures | Planned |
| Phase 6 | Decentralized Discovery Network — federated registries | Planned |

---

## 8. Potential Applications

- **Multi-agent collaboration networks:** Teams of specialized agents coordinating through UACP to solve complex, multi-domain problems
- **AI service marketplaces:** Providers registering capabilities in UACP registries, enabling automated procurement of AI services
- **Distributed AI assistants:** Personal agents that dynamically discover and compose services from across the internet
- **IoT intelligence networks:** Smart devices exposing UACP interfaces for autonomous coordination
- **Automated research systems:** Research agents discovering data sources, analysis tools, and peer agents for collaborative investigation

---

## 9. Conclusion

The internet was built for humans to browse and developers to integrate. As AI agents become increasingly autonomous, a new protocol layer is needed — one designed from the ground up for machines to discover, communicate with, and trust one another.

UACP provides this layer. By defining standard mechanisms for identity, capability declaration, discovery, task execution, and trust verification, UACP enables AI agents to operate as first-class participants in the internet ecosystem.

The protocol is intentionally simple — HTTP transport, JSON payloads, minimal mandatory endpoints — because adoption depends on low barriers to entry. Any existing API can become UACP-compatible with minimal changes. Any agent framework can integrate UACP as a discovery and routing layer.

The goal is not to replace existing infrastructure, but to make it accessible to autonomous intelligence. UACP is the addressing and routing layer for the Internet of AI Agents.

---

## References

1. Anthropic. "Model Context Protocol (MCP)." 2024.
2. OpenAI. "Function Calling and Tool Use." 2023.
3. Google DeepMind. "Agent-to-Agent Protocol." 2025.
4. LangChain. "LangGraph: Multi-Agent Orchestration." 2024.
5. Microsoft. "AutoGen: Multi-Agent Conversation Framework." 2023.

---

*Copyright 2026 Ankur Singh. Licensed under Apache License 2.0.*
