[![CI](https://github.com/muthu-madan-kumar/aiops-incident-triage-copilot/actions/workflows/ci.yml/badge.svg)](https://github.com/muthu-madan-kumar/aiops-incident-triage-copilot/actions/workflows/ci.yml)

# AIOps Incident Triage, MCP Tooling & Automated RCA Copilot

An enterprise-grade **Agentic AI & AIOps Copilot** designed to accelerate Root Cause Analysis (RCA) and reduce Mean Time to Resolution (MTTR) for P1/P2 production incidents. 

Built using **Model Context Protocol (MCP)** tool-calling, **Agentic RAG** over Standard Operating Procedures (SOPs), strict **Pydantic** structured outputs, and an **LLM-as-a-Judge** evaluation harness to prevent hallucinations.

---

## High-Level Architecture (HLD)

```text
  [ P1/P2 Incident Alert ]
             │
             ▼
┌─────────────────────────┐      MCP Protocol       ┌──────────────────────────────┐
│  AIOps Triage Agent     │ ◄─────────────────────► │  MCP Telemetry Server        │
│  (Google GenAI SDK)     │                         │  • fetch_service_logs()      │
└────────────┬────────────┘                         │  • get_latency_metrics()     │
             │                                      │  • check_recent_deployments()│
             │ Semantic Search                      └──────────────────────────────┘
             ▼
┌─────────────────────────┐
│  Agentic RAG Retriever  │
│  (SOP Runbooks & KB)    │
└────────────┬────────────┘
             │
             ▼
┌─────────────────────────┐      Groundedness       ┌──────────────────────────────┐
│  Structured RCA Draft   │ ──────────────────────► │  LLM-as-a-Judge Guardrail    │
│  (Pydantic Schema)      │                         │  (Hallucination Verification)│
└─────────────────────────┘                         └──────────────┬───────────────┘
                                                                   │
                                                                   ▼
                                                      [ Verified RCA & Fix Plan ]

# Demo Triage
╭───────────────────────────────────────────────╮
│ AIOps Incident Triage & Automated RCA Copilot │
│ Target Incident: INC-2026-0412                │
╰───────────────────────────────────────────────╯
  [MCP] Spawning Telemetry MCP Server subprocess & connecting via stdio...
  [MCP] Connected! Discovered 4 MCP tools + Agentic RAG retriever.
  [Tool Call] get_incident_details({"incident_id": "INC-2026-0412"})
  [Tool Call] get_service_metrics({"service_name": "checkout-api"})
  [Tool Call] get_service_metrics({"service_name": "aem-dispatcher"})
  [Tool Call] get_service_metrics({"service_name": "payment-gateway-adapter"})
  [Tool Call] fetch_service_logs({"service_name": "checkout-api", "limit": 20})
  [Tool Call] fetch_service_logs({"limit": 10, "service_name": "aem-dispatcher"})
  [Tool Call] fetch_service_logs({"service_name": "payment-gateway-adapter", "limit": 10})
  [Tool Call] check_recent_deployments({"service_name": "checkout-api"})
  [Tool Call] check_recent_deployments({"service_name": "aem-dispatcher"})
  [Tool Call] check_recent_deployments({"service_name": "payment-gateway-adapter"})
  [Tool Call] search_sop_runbooks({"query": "SQLAlchemyQueuePoolTimeout checkout-api QueuePool limit reached"})
  [Tool Call] search_sop_runbooks({"query": "SOP-OPS-104 remediation rollback mitigation"})
  [Agent] Investigation complete after 8 reasoning steps.
  [Synthesis] Generating structured Pydantic RCA Report (attempt 1)...
  [Guardrail] Running LLM-as-a-Judge hallucination & groundedness audit...
  [Judge Verdict] PASS (Groundedness: 1.00)


╭──────────────────────────────────────── Verified RCA Report — INC-2026-0412 ─────────────────────────────────────────╮
│ Root Cause Service: checkout-api                                                                                     │
│ Correlated Change ID: CHG-99812                                                                                      │
│ Matched SOP Runbook: SOP-OPS-104                                                                                     │
│ Verified Healthy Services: payment-gateway-adapter                                                                   │
│                                                                                                                      │
│ Executive Summary:                                                                                                   │
│ A P1 checkout outage occurred causing 504 Gateway Timeouts across EU/APAC storefronts due to database connection     │
│ pool exhaustion in checkout-api following deployment CHG-99812. The pool saturated at 35 total connections because   │
│ synchronous inventory lock checks were introduced inside the active transaction block, blocking upstream requests.   │
│ Payment gateway adapters remained healthy while ingress proxies experienced 30-second timeouts.                      │
│                                                                                                                      │
│ Technical Root Cause:                                                                                                │
│ Deployment CHG-99812 introduced synchronous inventory lock checks inside the checkout transaction block while        │
│ leaving the database connection pool at its default capacity of 25. Under incoming traffic,                          │
│ OrderLockService.acquire_lock held database connections open waiting for idle connections from azure-sql-orders,     │
│ rapidly exhausting the QueuePool limit of size 25 with overflow 10 (total 35 active connections). This triggered     │
│ SQLAlchemyQueuePoolTimeout exceptions and elevated p99 latency to 29,850ms, causing upstream 30,000ms gateway        │
│ timeouts on aem-dispatcher.                                                                                          │
╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
                                             Telemetry & MCP Evidence Trail
┏━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Source / Timestamp   ┃ Service                 ┃ Factual Observation                                                 ┃
┡━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ 2026-12-23T11:50:00Z │ checkout-api            │ Deployment CHG-99812 enabled synchronous inventory lock check       │
│                      │                         │ inside checkout transaction block with DB max_pool_size left at     │
│                      │                         │ default 25.                                                         │
├──────────────────────┼─────────────────────────┼─────────────────────────────────────────────────────────────────────┤
│ 2026-12-23T12:08:11Z │ aem-dispatcher          │ Upstream proxy timeout waiting for /api/v2/checkout/submit          │
│                      │                         │ (30000ms).                                                          │
├──────────────────────┼─────────────────────────┼─────────────────────────────────────────────────────────────────────┤
│ 2026-12-23T12:09:44Z │ payment-gateway-adapter │ External PSP handshake healthy; avg latency 145ms with 0.01% error  │
│                      │                         │ rate.                                                               │
├──────────────────────┼─────────────────────────┼─────────────────────────────────────────────────────────────────────┤
│ 2026-12-23T12:10:02Z │ checkout-api            │ SQLAlchemyQueuePoolTimeout: QueuePool limit of size 25 overflow 10  │
│                      │                         │ reached, connection timed out, timeout 30.00.                       │
├──────────────────────┼─────────────────────────┼─────────────────────────────────────────────────────────────────────┤
│ 2026-12-23T12:11:19Z │ checkout-api            │ Transaction rollback on OrderLockService.acquire_lock(): waiting    │
│                      │                         │ for idle connection from azure-sql-orders.                          │
├──────────────────────┼─────────────────────────┼─────────────────────────────────────────────────────────────────────┤
│ get_service_metrics  │ checkout-api            │ db_active_connections reached db_max_connections_with_overflow at   │
│                      │                         │ 35 (CRITICAL_SATURATION), p99 latency reached 29850ms, and          │
│                      │                         │ http_5xx_rate_percent reached 42.3%.                                │
└──────────────────────┴─────────────────────────┴─────────────────────────────────────────────────────────────────────┘
╭────────────────────────────────── Immediate Remediation Protocol (MTTR Reduction) ───────────────────────────────────╮
│ 1. Roll back deployment CHG-99812 via GitLab CI (git revert or Helm rollback to previous stable tag).                │
│ 2. If rollback is blocked, increase DB_POOL_SIZE to 60 and DB_MAX_OVERFLOW to 20 via Azure App Configuration.        │
╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯
╭─────────────────────────────────────── LLM-as-a-Judge Hallucination Guardrail ───────────────────────────────────────╮
│ Verdict: PASS  |  Groundedness Score: 1.00                                                                           │
│ Audit Summary: All technical claims, metrics, log extracts, Change IDs (CHG-99812), SOP ID (SOP-OPS-104), and        │
│ remediation/preventive action steps are fully verified and strictly grounded in the raw tool outputs and SOP chunks  │
│ without any hallucinations.                                                                                          │
╰──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────╯