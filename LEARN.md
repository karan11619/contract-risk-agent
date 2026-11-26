# Learn how this project works (beginner's guide)

Read this on **Sunday 29 Nov**, after the app is running. It takes about 90 minutes.
By the end you should be able to explain every part of the project in your viva.

---

## 1. The big picture in one minute

A **chatbot** answers a question. An **agent** is given a *goal* and works towards it in steps,
using **tools**, until it is done.

Our goal: *"Review this contract and tell me which clauses are risky for my side."*

```
          ┌──────────────────────────── AGENT ────────────────────────────┐
contract →│ 1 Understand → 2 Plan → 3 Investigate (loop × 8) → 4 Summarise │→ findings
          └───────────────────────────────┬───────────────────────────────┘
                                          ↓
                              5 Human accepts / rejects → final report
```

Step 3 is the "agentic" heart: for each clause type the AI **thinks → calls a tool → reads the result → thinks again**
until it records a finding.

---

## 2. Words you must know

| Word | Plain meaning | Where in this project |
|---|---|---|
| **LLM** (Large Language Model) | The AI "brain" that reads text and writes text, e.g. Llama, Gemini, GPT, Claude | `agent/llm.py` |
| **API / API key** | A way for our program to talk to the AI over the internet; the key is your password for it | `.env` |
| **Prompt** | The instructions + text we send to the LLM | the long strings in `agent/agent.py` |
| **Token** | A piece of a word (~¾ of a word). Free tiers limit tokens per minute | `usage` in the trace |
| **Tool / function calling** | We describe Python functions to the LLM; it replies "please run `search_contract('termination')`"; our code runs it and sends back the result | `agent/tools.py` |
| **Agent loop** | Repeat: ask LLM → run the tool it asked for → give it the result → ask again | `investigate()` in `agent/agent.py` |
| **RAG** (Retrieval-Augmented Generation) | Before the AI answers, *retrieve* the relevant text and put it in the prompt, so it answers from real data | `search_contract` + `agent/retriever.py` |
| **BM25** | A classic keyword-ranking formula (used by search engines) that we use for retrieval | `agent/retriever.py` |
| **Playbook** | Our rulebook: which clauses to check and what counts as low / medium / high risk | `data/playbook.json` |
| **Guardrail** | A safety check on the AI's output. Ours rejects quotes that are not really in the contract (stops **hallucination**) | `excerpt_is_real()` in `agent/tools.py` |
| **Hallucination** | When an AI confidently makes something up | - |
| **Human-in-the-loop (HITL)** | A person approves the AI's work before it is final | Accept/Reject in `app.py` |
| **Baseline** | A simple non-AI method to compare against. If the AI can't beat it, the AI isn't adding value | `agent/baseline.py` |
| **Precision / Recall / F1** | Precision: of what it flagged, how much was right. Recall: of what it *should* flag, how much it found. F1: a balance of both | `evaluate.py` |
| **Dev set / Test set** | Data you tuned on vs. data you kept aside to test fairly | contracts 1-4 vs 5-7 |
| **MCP** (Model Context Protocol) | A standard "plug" for connecting tools to AI agents. Our tools are plain Python; MCP is a future extension | - |

---

## 3. Follow one review, step by step

Open the app, choose sample **3_freelance_developer_agreement.txt**, run it, and open **"Agent trace"**.
Match each line of the trace to the code:

1. **Read the file** - `document.py` → `load_text()` reads the PDF/TXT; `split_into_sections()` cuts it into
   sections C1, C2, ... using headings like `4. TERMINATION`.
2. **Understand** - `agent.py` → `understand()` sends the first 2,500 characters to the LLM and asks for JSON
   with the contract type and parties.
3. **Plan** - the plan is the list of 8 clause types in `playbook.json`.
4. **Investigate** - `investigate()` runs once per clause type:
   - it first searches the contract itself and puts the top 3 sections in the prompt (this is RAG),
   - it gives the LLM three tools (`search_contract`, `read_section`, `record_finding`),
   - loop (max 5 turns): the LLM either calls a tool or answers; we run the tool and append the result,
   - when `record_finding` succeeds, the clause is done.
   - If the LLM's quote is invented, the guardrail returns an error and the LLM must try again
     (look for "⚠️ Tool said: The excerpt is not an exact quote" in the trace).
   - If the LLM never finishes, the rule-based baseline is used instead and labelled **[Fallback]**.
5. **Summarise** - `summarise()` asks the LLM for a short plain-English summary of the risky findings.
6. **Score** - `report.py` → `overall_risk()`: 2+ high = High; 1 high or 2+ medium = Medium; else Low.
7. **Human review** - you Accept/Reject; `build_report()` writes the final Markdown report.

---

## 4. Read the code in this order

1. `data/playbook.json` - no code, just rules. Read the risk rules for 2-3 clause types.
2. `agent/llm.py` - ~80 lines. Notice: one class works for Groq, Gemini, OpenAI and Ollama.
3. `agent/tools.py` - read `SCHEMAS` (how tools are described to the AI) and `excerpt_is_real()` (the guardrail).
4. `agent/agent.py` - read `run()` first, then `investigate()`. This is the agent.
5. `agent/baseline.py` - see how "dumb" keyword rules work, and why they break on new wording.
6. `evaluate.py` - how the scores are calculated.
7. `app.py` - only skim; it is just the user interface.

You do not need to understand every line of Python. You need to explain **what each file does and why**.

---

## 5. Try these experiments (great for your report and viva)

1. **Change a rule.** In `playbook.json`, change the liability rule so a 3-month cap counts as *high*. Re-run sample 4.
   The AI's answer changes, but no code changed. That's the point of a playbook.
2. **Upload a PDF.** Use a file from `data/sample_pdfs/` with "Upload my own".
3. **Switch reviewing side.** Run sample 7 for "Client" instead of "Supplier". Risks flip, because risk depends on whose side you're on.
4. **Compare models.** Change `MODEL` in `.env` (e.g. a smaller, faster model) and run `evaluate.py` again. Record the scores.
5. **Run the evaluation** and copy the table into your report.

---

## 6. Likely viva questions, and how to answer

**Q: What makes this "agentic" and not just a chatbot?**
It works towards a goal in multiple steps, decides itself which tool to use next (search, read, record),
reacts to tool results (including errors from the guardrail), and loops until each task is done.

**Q: Where is RAG used?**
Contracts are split into sections and indexed with BM25. For each clause type the most relevant sections are
retrieved and given to the LLM, and the LLM can search again with its own queries.

**Q: Why BM25 and not embeddings / a vector database?**
It is free, fast, runs on any laptop, needs no extra model download, and contracts use fairly standard wording.
Embeddings would help with very different wording; that is listed as future work.

**Q: How do you stop the AI from making things up?**
Three ways: (1) it must quote the contract word-for-word and a guardrail checks the quote really exists;
(2) the playbook gives explicit risk rules; (3) a human reviews every finding before the report is final.

**Q: How did you evaluate it?**
7 fictional contracts × 8 clause types = 56 labelled decisions. We measure detection precision/recall/F1,
risk-level accuracy, and high-risk recall, and compare with a rule-based baseline. Contracts 5-7 were held out:
the baseline rules were never tuned on them, so they give a fair comparison.

**Q: Why does the baseline score so well on contracts 1-4?**
Its rules were written while looking at those contracts (it is "overfitted"). On the unseen contracts 5-7, which
use different wording ("roll over" instead of "automatically renew"), it misses most high risks. The AI agent
understands meaning, not just keywords.

**Q: What are the limitations?**
Small, self-labelled test set; only 8 clause types; BM25 can miss unusual wording; free-tier rate limits make it
slow; it is not legal advice; scanned PDFs are not supported.

**Q: Future work?**
Evaluate on the public CUAD dataset (510 real contracts labelled by lawyers); add vector-embedding search; expose
the tools via MCP; use a framework like LangGraph for more complex workflows; add OCR for scanned PDFs;
export the report to Word/PDF.

---

## 7. If something breaks during your demo

Switch the sidebar to **Demo mode (rules, no AI)**. The app keeps working without internet or an API key,
and you can explain the difference between the two modes.
