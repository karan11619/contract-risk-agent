# 📄 Contract Risk Review Agent

**An agentic AI system that reviews contracts, finds risky clauses, explains them in plain English, and lets a human approve every finding before the final report is produced.**

Capstone project · Agentic AI · Python · Streamlit · OpenAI-compatible LLMs (Groq / Gemini / OpenAI / Ollama)

> ⚠️ This is an educational project, not legal advice. All sample contracts are fictional.

---

## Table of contents
1. [Problem statement](#1-problem-statement)
2. [What the agent does](#2-what-the-agent-does)
3. [Screenshots](#3-screenshots)
4. [Architecture](#4-architecture)
5. [Tech stack](#5-tech-stack)
6. [Project structure](#6-project-structure)
7. [Installation (Windows)](#7-installation-windows)
8. [Usage](#8-usage)
9. [Configuration](#9-configuration)
10. [Customising the playbook](#10-customising-the-playbook)
11. [Evaluation](#11-evaluation)
12. [Testing](#12-testing)
13. [Troubleshooting](#13-troubleshooting)
14. [Limitations and future work](#14-limitations-and-future-work)
15. [Author](#15-author)

---

## 1. Problem statement

Small businesses, freelancers and students sign contracts without a lawyer. The risky parts (unlimited liability,
one-sided termination, hidden auto-renewals, broad IP grabs, worldwide non-competes) are easy to miss in pages of legal text.

A plain chatbot is not enough: it can miss clauses, invent text that isn't in the contract, and give no way to check
its work. This project builds an **AI agent** that works through the contract **step by step with tools**, **quotes the
exact contract text** for every finding, and keeps a **human in the loop** for the final decision.

## 2. What the agent does

| # | Step | What happens | Agentic concept |
|---|---|---|---|
| 1 | **Understand** | Reads the start of the contract, identifies its type and the parties | LLM reasoning |
| 2 | **Plan** | Loads a checklist of 8 clause types and their risk rules from the playbook | Planning |
| 3 | **Investigate** | For each clause type runs a loop: *think → call a tool → read the result → repeat* until it records a finding | Tool use, agent loop, RAG |
| 4 | **Guardrail** | Rejects any quote that does not really appear in the contract; the agent must retry | Hallucination control |
| 5 | **Fallback** | If the AI fails on a clause, a rule-based reviewer fills in (clearly labelled) | Reliability |
| 6 | **Summarise** | Writes a plain-English executive summary | LLM generation |
| 7 | **Human review** | A person accepts or rejects each finding, then downloads the final report | Human-in-the-loop |

**Clause types checked:** Termination · Limitation of Liability · Indemnification · Automatic Renewal · Payment Terms ·
Confidentiality · Non-Compete · Intellectual Property Ownership.

Each finding contains: status (found / not found), **risk level** (🔴 high / 🟠 medium / 🟢 low), the **section id**,
an **exact quote**, the **reason** (linked to the playbook rule) and a **suggested change** to negotiate.

## 3. Screenshots

### Home page
![Home page](docs/screenshots/01_home.png)

### Review results and overall risk
![Review results](docs/screenshots/02_review_results.png)

### Human-in-the-loop review (accept / reject each finding)
![Human review](docs/screenshots/03_human_review.png)

### Final report preview
![Report preview](docs/screenshots/04_report_preview.png)

### Evaluation tab
![Evaluation](docs/screenshots/05_evaluation.png)

### How it works tab
![How it works](docs/screenshots/06_how_it_works.png)

### AI agent running live (tool calls and findings)
![AI agent running](docs/screenshots/07_ai_agent_running.png)

### AI agent results
![AI agent results](docs/screenshots/08_ai_results.png)

*Screenshots 01–06 show the app in Demo mode (rule-based reviewer). Screenshots 07–08 show the AI agent mode.*

## 4. Architecture

### 4.1 System overview

```mermaid
flowchart LR
    U([👤 User]) -->|upload PDF / TXT| UI[Streamlit web app<br/>app.py]
    UI --> DOC[Document loader<br/>document.py<br/>PDF → text → sections]
    DOC --> AG

    subgraph AG[🤖 Contract Review Agent — agent.py]
        direction TB
        S1[1 · Understand<br/>contract type & parties] --> S2[2 · Plan<br/>8 clause types]
        S2 --> S3[3 · Investigate loop<br/>per clause type]
        S3 --> S4[4 · Summarise]
    end

    PB[(Playbook<br/>playbook.json<br/>risk rules)] --> S2
    S3 <-->|tool calls| TOOLS
    subgraph TOOLS[🔧 Tools — tools.py]
        T1[search_contract]
        T2[read_section]
        T3[record_finding<br/>+ quote guardrail]
    end
    T1 --> RET[BM25 retriever<br/>retriever.py]
    AG <-->|chat + tool schemas| LLM[(LLM API<br/>Groq / Gemini /<br/>OpenAI / Ollama<br/>llm.py)]
    S3 -.fallback.-> BASE[Rule-based reviewer<br/>baseline.py]
    S4 --> HITL[5 · Human review<br/>accept / reject]
    HITL --> REP[Final report<br/>report.py → .md]
    REP --> U
```

### 4.2 The agent loop for one clause type

```mermaid
sequenceDiagram
    participant A as Agent (agent.py)
    participant L as LLM
    participant T as Tools (tools.py)
    A->>T: search_contract(playbook queries)
    T-->>A: top 3 matching sections (RAG context)
    A->>L: task + risk rules + context + tool definitions
    loop up to 5 turns
        L-->>A: tool call, e.g. read_section("C5")
        A->>T: run tool
        T-->>A: result
        A->>L: tool result
    end
    L-->>A: record_finding(risk, exact quote, reason)
    A->>T: record_finding
    alt quote not in contract
        T-->>A: ❌ error "not an exact quote"
        A->>L: error → model retries with a real quote
    else quote verified
        T-->>A: ✅ saved
    end
```

### 4.3 Components

| Component | File | Responsibility |
|---|---|---|
| Web UI | `app.py` | Upload/select contract, live agent progress, human review, report download, evaluation |
| Agent | `agent/agent.py` | Orchestrates understand → plan → investigate → summarise; handles errors and fallback |
| Tools | `agent/tools.py` | `search_contract`, `read_section`, `record_finding`; JSON schemas sent to the LLM; quote-verification guardrail |
| Retriever | `agent/retriever.py` | BM25 keyword ranking over contract sections (the retrieval step of RAG) |
| Document loader | `agent/document.py` | Reads PDF/TXT, splits into numbered sections (C1, C2, …) |
| LLM client | `agent/llm.py` | One OpenAI-compatible client for Groq, Gemini, OpenAI and Ollama; automatic retry on rate limits |
| Playbook | `data/playbook.json` | Clause types, search queries and low/medium/high risk rules: the agent's "policy" |
| Baseline | `agent/baseline.py` | Keyword + regex reviewer used for demo mode, fallback and evaluation comparison |
| Report | `agent/report.py` | Overall risk score and the final Markdown report including human decisions |
| Evaluation | `evaluate.py` | Precision / recall / F1, risk accuracy and high-risk recall vs hand-made labels |

### 4.4 Key design decisions

- **One small loop per clause type (planner–worker pattern)** instead of one long conversation. This keeps prompts
  short, which suits free-tier token limits and smaller models, and makes each decision easy to inspect.
- **Exact-quote guardrail.** The LLM must cite the contract word-for-word; quotes are verified with fuzzy matching.
  This makes hallucinated evidence impossible to record.
- **Playbook as data.** Risk policy lives in JSON, so behaviour changes without code changes.
- **BM25 instead of vector embeddings.** Free, fast, offline, no model download, and suited to the standard
  vocabulary of contracts.
- **Provider-agnostic LLM layer.** Any OpenAI-compatible API works; switching provider is a one-line change in `.env`.
- **Baseline + held-out test set.** Shows honestly whether the AI adds value beyond simple rules.

## 5. Tech stack

| Layer | Technology |
|---|---|
| Language | Python 3.10+ |
| UI | Streamlit |
| LLM access | `openai` Python SDK (OpenAI-compatible API) |
| Default LLM | Groq `openai/gpt-oss-120b` (free tier) |
| Retrieval | `rank-bm25` |
| PDF parsing | `pypdf` |
| Config | `python-dotenv` (`.env` file) |

## 6. Project structure

```
contract-review-agent/
├── app.py                    Streamlit web interface
├── evaluate.py               Evaluation: AI agent vs baseline
├── check_setup.py            Verifies API key, lists models, tests tool calling
├── agent/
│   ├── agent.py              The agent (workflow + loop)
│   ├── tools.py              Tools + quote guardrail
│   ├── retriever.py          BM25 retrieval
│   ├── document.py           PDF/TXT loading and section splitting
│   ├── llm.py                LLM client (Groq / Gemini / OpenAI / Ollama)
│   ├── baseline.py           Rule-based reviewer
│   ├── playbook.py           Playbook loader
│   └── report.py             Risk score + Markdown report
├── data/
│   ├── playbook.json         Clause types and risk rules
│   ├── labels.json           Ground-truth labels for the 7 sample contracts
│   ├── samples/              7 fictional contracts (.txt)
│   └── sample_pdfs/          Same contracts as PDF
├── tests/test_agent_loop.py  Offline test of the agent loop with a fake LLM
├── results/                  Evaluation output (.md + .csv)
├── docs/screenshots/         README images
├── setup.bat · run.bat · check_setup.bat   Windows helpers
├── requirements.txt
├── .env.example              Configuration template (copy to .env)
├── LEARN.md                  Beginner's guide to the concepts and code
└── README.md
```

## 7. Installation (Windows)

**Prerequisites:** Windows 10/11, internet connection, about 1 GB free disk space.

### Step 1 — Install Python
1. Download from https://www.python.org/downloads/ and run the installer.
2. **Tick "Add python.exe to PATH"** on the first screen, then click **Install Now**.
3. Check: open Command Prompt (`Win` → type `cmd` → Enter) and run `python --version`.

### Step 2 — Get the code
```
git clone https://github.com/karan11619/contract-risk-agent.git
cd contract-risk-agent
```
(or download the ZIP from GitHub and extract it).

### Step 3 — Install dependencies
Double-click **`setup.bat`**. It creates a virtual environment (`.venv`), installs `requirements.txt` and creates `.env`.

<details><summary>Manual alternative (any OS)</summary>

```
python -m venv .venv
.venv\Scripts\activate          # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # macOS/Linux: cp .env.example .env
```
</details>

### Step 4 — Get a free API key (Groq)
1. Sign up at https://console.groq.com → **API Keys** → **Create API Key** → copy it (starts with `gsk_`).
2. Open `.env` in Notepad and set:
   ```
   PROVIDER=groq
   API_KEY=gsk_your_key_here
   MODEL=openai/gpt-oss-120b
   ```
3. Double-click **`check_setup.bat`** → you should see **✅ Success!**

> 🔒 Never commit `.env`. It is already listed in `.gitignore`.

### Step 5 — Run
Double-click **`run.bat`** (or `streamlit run app.py`). The app opens at **http://localhost:8501**.

## 8. Usage

1. **Review a contract** tab → choose a sample or **Upload my own** (PDF/TXT).
2. Check **Reviewing for (your side)**, e.g. *Customer*, *Contractor*. Risk is judged from this party's view.
3. Click **▶ Run review** and watch the agent's steps live.
4. Read the findings, **Accept / Reject** each one, add notes.
5. Click **⬇ Download final report (.md)**.
6. Expand **Agent trace** to see every tool call and token usage.

**Modes** (sidebar): **AI agent** (needs API key) or **Demo mode** (rule-based, works offline, no key).

**Command line:**
```
.venv\Scripts\activate
python evaluate.py               # full evaluation (AI agent + baseline)
python evaluate.py --baseline    # baseline only, no key needed
python check_setup.py            # verify configuration
python tests\test_agent_loop.py  # offline agent-loop test
```

## 9. Configuration

All settings are in `.env`:

| Variable | Values | Notes |
|---|---|---|
| `PROVIDER` | `groq` · `gemini` · `openai` · `ollama` | API endpoint is chosen automatically |
| `API_KEY` | your key | Not needed for `ollama` |
| `MODEL` | model id | Run `check_setup.bat` to list available models |

| Provider | Get a key | Example model |
|---|---|---|
| Groq (free) | https://console.groq.com | `openai/gpt-oss-120b` |
| Google Gemini (free tier) | https://aistudio.google.com | a "flash" model from `check_setup` |
| OpenAI (paid) | https://platform.openai.com | `gpt-4o-mini` |
| Ollama (local, free) | https://ollama.com | `llama3.1` |

## 10. Customising the playbook

`data/playbook.json` defines each clause type:

```json
{
  "id": "termination",
  "name": "Termination",
  "question": "How and when can each party end the contract?",
  "search_queries": ["termination terminate notice end agreement"],
  "risk_rules": {
    "low": "Both parties can terminate on similar terms ...",
    "medium": "Termination rights are unequal ...",
    "high": "The other party can terminate at any time ..."
  },
  "detect_patterns": ["terminat"],
  "high_patterns": ["for any reason"],
  "medium_patterns": ["for convenience"]
}
```

- `risk_rules` are given to the **AI agent** in its prompt.
- `detect_patterns`, `high_patterns`, `medium_patterns` are used only by the **baseline**.
- To add a clause type (e.g. *Governing Law*), add an entry and, for evaluation, add labels in `data/labels.json`.

## 11. Evaluation

### Method
- **Dataset:** 7 fictional contracts × 8 clause types = **56 labelled decisions** (`data/labels.json`), each labelled
  *present / absent* and *low / medium / high* risk using the playbook rules, from the stated party's point of view.
- **Split:** contracts 1–4 = **development set** (the baseline's keyword rules were written on these);
  contracts 5–7 = **held-out test set** (different wording, e.g. "roll over" instead of "automatically renew";
  nothing was tuned on them).
- **Systems compared:** rule-based baseline vs AI agent.
- **Metrics:**
  - *Detection precision / recall / F1*: does the system correctly say whether a clause exists?
  - *Risk accuracy*: for clauses that exist and were found, is the risk level exactly right?
  - *High-risk recall*: of truly high-risk clauses, how many were flagged high? (most important, since missing a dangerous clause is the worst error)

### Baseline results

| Metric | Dev set (1–4) | **Held-out test set (5–7)** |
|---|---|---|
| Detection F1 | 100% | 83% |
| Risk accuracy | 89% | 33% |
| **High-risk recall** | 100% | **10%** |

The baseline looks perfect on the contracts its rules were written for, but on unseen wording it catches only
**1 in 10 high-risk clauses**. Keyword rules overfit; they do not understand meaning.

### AI agent results
Run `python evaluate.py` (or the **Evaluation** tab → *Run full evaluation with AI*). The full comparison table is
written to [`results/evaluation_results.md`](results/evaluation_results.md) and per-clause details to
`results/evaluation_details.csv`.

## 12. Testing

`tests/test_agent_loop.py` runs the whole agent with a **fake LLM** (no internet, no key) and checks that:
- the agent records all 8 clause types,
- the guardrail **rejects an invented quote** and the agent recovers,
- the agent recovers when the model answers without calling a tool,
- an unknown tool / unfinished clause falls back to the baseline with a `[Fallback]` label,
- human decisions appear in the final report.

```
python tests\test_agent_loop.py
```

## 13. Troubleshooting

| Problem | Cause | Fix |
|---|---|---|
| `'python' is not recognized` | Python not on PATH | Reinstall Python and tick **Add python.exe to PATH**; restart the PC |
| `run.bat` window closes immediately | Setup not done | Run `setup.bat` first |
| Blue "Windows protected your PC" box | New, unsigned `.bat` file | **More info → Run anyway** |
| Browser doesn't open | — | Open http://localhost:8501 manually |
| Sidebar says "No API key found" | `.env` missing or key not saved | Check `.env` exists (not `.env.txt`), key pasted, file saved; restart `run.bat` |
| Can't see `.env` in File Explorer | Hidden / no extensions | File Explorer → View → Show → **File name extensions** + **Hidden items** |
| `401 Invalid API key` | Wrong / expired key | Re-copy the key, no spaces or quotes; `PROVIDER` must match the key |
| `404 model ... does not exist` | Model retired by provider | Run `check_setup.bat`, pick a listed model, update `MODEL=` |
| `429 rate limit` / review is slow | Free-tier per-minute limit | Normal: the app waits and retries automatically. Wait, or use a smaller model |
| Findings marked `[Fallback]` | AI didn't finish that clause | Re-run; try a stronger model. Fallback keeps the review complete |
| "Could not read text from this PDF" | Scanned image PDF | Use a text-based PDF or a .txt file |
| `ModuleNotFoundError` | Virtual env not active / setup failed | Re-run `setup.bat`; use `run.bat` to start |
| Port 8501 already in use | App already running | Close the other `run.bat` window, or `streamlit run app.py --server.port 8502` |
| Demo during presentation fails (no internet) | — | Switch sidebar to **Demo mode** — works offline |

## 14. Limitations and future work

**Limitations**
- Small, self-labelled evaluation set (7 contracts) → results are indicative, not statistically strong.
- 8 clause types only; no clause-to-clause reasoning (e.g. a cap that excludes indemnities).
- BM25 can miss clauses written in very unusual language.
- Free-tier rate limits make reviews take minutes.
- No OCR for scanned PDFs. Output is Markdown only.
- Not legal advice.

**Future work**
- Evaluate on **CUAD** (Contract Understanding Atticus Dataset: 510 real contracts labelled by lawyers).
- Add vector-embedding retrieval (hybrid BM25 + embeddings).
- Expose the tools as an **MCP server** so any MCP-compatible agent can use them.
- Use an agent framework (e.g. LangGraph) for branching workflows and persistence.
- Generate suggested redlines (rewritten clauses) and export to Word/PDF.
- OCR support and multi-language contracts.

## 15. Author

**[karan11619](https://github.com/karan11619)** · Capstone project in Agentic AI, 2026.

See [`LEARN.md`](LEARN.md) for a beginner-friendly explanation of every concept and file in this project.
