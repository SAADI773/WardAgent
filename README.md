#  WardAgent

> **The auditable ward workflow agent.**
> Agentic AI that owns a closed clinical loop — risk flag → escalation — with confidence-aware abstention, a full decision audit log, and clinician override.

[![Python](https://img.shields.io/badge/Python-3.11%2B-blue)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-green)](https://fastapi.tiangolo.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-lightgrey)](LICENSE)

---

##  What it does

Most clinical AI *predicts and displays*. **WardAgent acts** — it watches ward data, runs a multi-step workflow, and either **takes a safe action** or **explicitly abstains and escalates to a human**, logging every decision.

**v1 loop: Deterioration / sepsis early warning → escalation**

1. **Watch** — poll vitals, labs, nursing notes for at-risk patients.
2. **Assess** — run risk model + rule checks.
3. **Decide** — act, or abstain if confidence < threshold.
4. **Escalate** — page the right clinician with a structured summary.
5. **Log** — write an immutable audit record of every step.

---

##  Core features

- ✅ **One closed loop** — deterioration → escalation (extensible)
- ✅ **Confidence-aware abstention** — agent refuses to act when unsure
- ✅ **Immutable audit log** — every action, input, model version, outcome
- ✅ **Clinician override** — one-click accept / reject / modify
- ✅ **Tool-chained planner** — EHR query → risk score → note drafter → pager
- ✅ **Simulation harness** — replay synthetic ward cases for evaluation
- ✅ **Safety-first** — no irreversible action without human confirmation

---

##  Architecture

```
┌──────────────────────────────────────────────────────────┐
│                     WardAgent Core                        │
│                                                           │
│  ┌─────────┐   ┌──────────┐   ┌──────────┐   ┌────────┐ │
│  │ Watcher │──▶│ Planner  │──▶│  Tools   │──▶│ Safety │ │
│  │ (poll)  │   │ (LLM+FSM)│   │ (EHR,    │   │ Layer  │ │
│  └─────────┘   └──────────┘   │  risk,   │   │(abstain│ │
│       ▲                       │  pager)  │   │ + log) │ │
│       │                       └──────────┘   └────────┘ │
│       │                                            │      │
│  ┌─────────────┐                          ┌────────▼───┐ │
│  │ Audit Store │◀─────────────────────────│ Clinician  │ │
│  │ (append-only)│                          │ Dashboard  │ │
│  └─────────────┘                          └────────────┘ │
└──────────────────────────────────────────────────────────┘
```

**Components:**
- **Watcher** — scheduled poller over ward data (FHIR / CSV / simulator)
- **Planner** — LLM + finite-state machine; decides next tool call
- **Tools** — `get_vitals()`, `get_labs()`, `compute_sepsis_risk()`, `draft_summary()`, `page_clinician()`
- **Safety Layer** — confidence threshold, action allowlist, abstention logic, audit writer
- **Audit Store** — append-only JSONL / Postgres
- **Dashboard** — FastAPI + minimal UI for override

---

##  Audit log schema (first-class)

Every agent step writes:

```json
{
  "event_id": "uuid",
  "timestamp": "2026-12-12T08:14:22Z",
  "patient_id": "pseudo-1234",
  "agent_version": "wardagent-0.1.0",
  "model_versions": {"risk": "sepsis-v2", "planner": "gpt-4o-2026"},
  "step": "compute_sepsis_risk",
  "inputs": {"vitals_window_min": 60},
  "output": {"risk": 0.81, "band": "high"},
  "confidence": 0.81,
  "action": "escalate",
  "human_override": null,
  "outcome": "paged_oncall"
}
```

> This schema is the product. It's what makes WardAgent **deployable**, not just demoable.

---

##  Quick start

```bash
git clone https://github.com/<you>/wardagent.git
cd wardagent
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # add API keys / thresholds
python -m wardagent.simulator --cases data/synthetic_wards/  # replay cases
uvicorn wardagent.api:app --reload                          # dashboard
```

---

##  Evaluation (v1)

| Metric | Target |
|--------|--------|
| Time-to-escalation vs baseline | −30% |
| Missed high-risk cases | <5% |
| False escalation rate | <15% |
| Clinician "would trust this action" (Likert) | ≥4/5 |
| Abstention precision | ≥90% |

Run: `python -m wardagent.eval --suite sepsis_sim_v1`

---

##  Roadmap

- [x] v0.1 — sepsis loop + audit log + dashboard
- [ ] v0.2 — handoff summary generation
- [ ] v0.3 — multi-patient queue + prioritization
- [ ] v0.4 — FHIR adapter (real EHR sandbox)
- [ ] v0.5 — external validation with clinician panel
- [ ] v1.0 — regulatory documentation pack (FDA-style)

---

##  Safety & ethics

- **Not a medical device (yet).** Research prototype only.
- **No autonomous irreversible actions.** Every escalation is human-confirmed or human-visible.
- **De-identified / synthetic data only** in the repo.
- **Abstention is a feature**, not a failure.

---

##  License

MIT — see [`LICENSE`](LICENSE).

---

##  References

- Agentic AI in precision medicine (2026 review)
- Sepsis-3 definitions & qSOFA
- FHIR R4 (for future EHR integration)
