<div align="center">
  <img src="docs/banner.svg" alt="FinPilot" width="720" />
</div>

<div align="center">

# FinPilot

**AI-Powered Financial Analysis Platform**

[![GitHub stars](https://img.shields.io/github/stars/weed33834/FinPilot?style=flat-square&logo=github&color=1E5BFF)](https://github.com/weed33834/FinPilot/stargazers)
[![License](https://img.shields.io/badge/license-MIT-1E5BFF.svg?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.10%20–%203.13-3776AB.svg?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg?style=flat-square&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-19-61DAFB.svg?style=flat-square&logo=react&logoColor=white)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.x-3178C6.svg?style=flat-square&logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![LangGraph](https://img.shields.io/badge/LangGraph-1.x-1C3C3C.svg?style=flat-square)](https://github.com/langchain-ai/langgraph)
[![CI](https://img.shields.io/github/actions/workflow/status/weed33834/FinPilot/ci.yml?style=flat-square&label=CI)](https://github.com/weed33834/FinPilot/actions)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-1E5BFF.svg?style=flat-square)](CONTRIBUTING.md)

**Your virtual finance department — bookkeeping, budgeting, treasury, tax, reporting and audit, in one conversation with your boss.**

> ⭐ **Like FinPilot? Star us on GitHub** to support the project and stay tuned for updates!

[Quick Start](#quick-start) · [Core Capabilities](#core-capabilities) · [Product Showcase](#product-showcase) · [Key Differentiators](#key-differentiators) · [Technology Stack](#technology-stack) · [FAQ](docs/FAQ.md) · [Roadmap](#roadmap) · [Contributing](#contributing)

</div>

---

<p align="center">
  <a href="README.md"><strong>English</strong></a> ·
  <a href="README.zh-CN.md">中文</a> ·
  <a href="README.ja.md">日本語</a>
</p>

---

## Overview

FinPilot is an open-source, enterprise-ready **virtual finance department** — a multi-agent system that replaces the finance function of a company (management accounting, bookkeeping, budgeting, treasury, reporting, audit). It is built for business owners and decision makers: you speak business language, the department (led by a virtual CFO coordinating specialist agents) does the accounting and reports back with computed, traceable, and auditable results. FinPilot enables you to:

- **Query data in plain language** — natural-language questions are translated into SQL and executed against your database.
- **Automate report generation** — template-based report generation with subscription push and approval workflows.
- **Ask questions over documents** — RAG-based Q&A over Excel, PDF, CSV, and DOCX files.
- **Run financial modeling** — DCF, DDM, LBO, WACC, comparables, and Monte Carlo simulations on deterministic code.

Every output is **computed by code and narrated by the model**, with a complete run-log for traceability and audit.

---

## Core Capabilities

| Area | Capability |
| :--- | :--- |
| 🤖 Conversational Q&A | Upload Excel/PDF/CSV/DOCX in chat; SSE streaming with live reasoning steps |
| 📊 Financial Modeling | DCF · DDM · LBO · WACC · comparables · Monte Carlo — deterministic, pure-Python calculators |
| 📑 Report Center | Template-based reports, subscription push, approval workflow; export to PDF / Excel / PPT / Markdown / JSON with export history |
| 🔍 RAG Document Q&A | BM25 + vector + RRF fusion retrieval; multi-format document parsers |
| 📈 LLM Usage & Cost | Per-user token/cost tracking, cost dashboard, monthly budget vs spend, per-model pricing |
| 🌐 Market Data | Real-time quotes, historical candles & fundamentals via agent tools (A/HK/US tickers) |
| 🎯 Agent Modes | ReAct · multi-agent investment debate · explainability (configurable per agent) |
| 🛡 Security & Compliance | Role-based access + scoped API keys, TOTP 2FA, PII masking, SQL-injection sandbox, prompt-injection guard, audit log |
| 📡 Run-Log | Live monitoring: logs, Q&A replay, module status, statistics |
| 🧰 Extensibility | Tools · Skills · MCP servers · code sandbox · prompt management |
| 💬 Chat-as-Control | Slash commands, role-filtered; full system administration from the chat interface |
| 📱 Mobile-First UI | Responsive mobile shell; desktop pages degrade gracefully |
| 🚨 Precise Error Handling | Layered error system (network / auth / client / server) with actionable diagnostics |

---

## Product Showcase

**Product demo (1:02, silent):** a live session — real login, real LLM calls, conversational Q&A with document upload, chart generation (`/chart`), slash-command management, and click-through navigation. Loading/loading-spinner segments were trimmed so only the core flows remain.

<p align="center">
  <img src="docs/media/demo_gif.gif" alt="FinPilot demo (animated)" width="720" />
</p>

<p align="center">
  <a href="docs/media/finpilot_demo.mp4">
    <img src="docs/media/demo_cover.png" alt="Watch full demo" width="720" />
  </a>
</p>

<sub>[▶ Watch demo](docs/media/finpilot_demo.mp4) · [Full-length demo (3:57)](docs/media/finpilot_demo_full.mp4) · [⬇ Download mp4](docs/media/finpilot_demo.mp4)</sub>

| Login | Dashboard |
|:---:|:---:|
| ![login](docs/screenshots/00-login-filled.png) | ![dashboard](docs/screenshots/dashboard.png) |

| Conversational Q&A | NL2SQL query result |
|:---:|:---:|
| ![agent](docs/screenshots/agent-answer.png) | ![queries](docs/screenshots/queries-result.png) |

| AI-generated report | Document management |
|:---:|:---:|
| ![reports](docs/screenshots/reports-generated.png) | ![documents](docs/screenshots/documents.png) |

| Security — 2FA setup | System settings |
|:---:|:---:|
| ![security](docs/screenshots/security-2fa-setup.png) | ![settings](docs/screenshots/admin_settings.png) |

| LLM providers (e.g. Aliyun Bailian) | MCP servers |
|:---:|:---:|
| ![providers](docs/screenshots/llm-providers.png) | ![mcp](docs/screenshots/admin_mcp-servers.png) |

---

## Key Differentiators

1. **Computed, not generated.** Financial calculations (DCF, WACC, backtesting, ratios, …) run on deterministic code. The model explains results — it does not fabricate numbers.
2. **Fully traceable.** Every API call, Q&A turn, and module operation is recorded in the run-log, enabling step-by-step replay and audit.
3. **Chat as a control plane.** A role-filtered command palette (`/`) lets administrators operate the entire system from the conversation; regular users only see what their permissions allow.

Additional enterprise features: RAG document Q&A (BM25 + vector + RRF fusion), Excel/PDF/DOCX parsing, role-based access with scoped API keys, TOTP 2FA, per-user LLM cost tracking, real-time market data tools, mobile-responsive UI, and a layered error system that identifies the exact layer of failure.

---

## Quick Start

```bash
git clone https://github.com/weed33834/FinPilot.git   # or any mirror below
cd FinPilot

# backend
python3 -m venv venv && source venv/bin/activate
pip install -e .
cp .env.example .env        # configure your LLM API key
uvicorn finpilot_equity.web_app.main:app --host 0.0.0.0 --port 8001

# frontend
cd frontend && npm install && npm run dev
```

Open `http://localhost:5174`, sign in with the auto-created admin account (`FINPILOT_ADMIN_EMAIL` / `FINPILOT_ADMIN_PASSWORD` in `.env`), and start querying.

> LLM providers are configured in **Admin → LLM Providers** (stored in the database, with env-var fallback). Any OpenAI-compatible endpoint is supported — Aliyun Bailian, DeepSeek, Zhipu, and others.

Docker deployment: `docker compose up -d` (Redis + PostgreSQL + backend + frontend). See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for details.

---

## Technology Stack

Python 3.10–3.13 · FastAPI · LangGraph · SQLAlchemy · Pydantic · React 19 · Vite · TypeScript · Tailwind 4 · Zustand · Recharts · i18next · pdfplumber · openpyxl · BM25 · SQLite/PostgreSQL · Redis · Docker

---

## Roadmap

- ✅ **v1/v2** — conversational Q&A, RAG, run-log, reports & approvals, security baseline, slash commands, financial validation engine, multi-agent debate, backtesting & factor mining, MCP/skill/tool management, i18n (en/zh), mobile-first
- 🚧 **v2.1** — real-time market data, knowledge-graph fusion, enterprise SSO

Full history in [CHANGELOG.md](CHANGELOG.md).

---

## Contributing

Issues and pull requests are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md). Report security issues via [SECURITY.md](SECURITY.md); do not disclose them in public issues.

---

## Mirrors

The same codebase is synchronized across three platforms — choose the one that works best for you.

| Platform | URL |
|----------|-----|
| **GitHub** | https://github.com/weed33834/FinPilot |
| **GitCode** | https://gitcode.com/badhope/FinPilot |
| **Gitee** | https://gitee.com/badhope/FinPilot |

---

## License

MIT — see [LICENSE](LICENSE).

> **Disclaimer:** for learning and research purposes only; not financial advice.
