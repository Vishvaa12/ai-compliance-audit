# AI Compliance & Audit Management — Audit Evidence Agent (PoC)

Auditors need machine-collected, tamper-evident proof of AI controls, approvals,
decisions, and risk treatment — mapped to recognised standards. This PoC is an
**Audit Evidence Agent**: submit an AI governance event and it maps the event to
controls, collects evidence from enterprise systems, makes a **deterministic
policy decision**, detects gaps, raises attestations, and emits an
auditor-ready evidence pack with a **tamper-evident audit trail**.

Standards covered: **ISO/IEC 42001, SOC 2, ISO/IEC 27001, NIST AI RMF**.

## Key design decisions

- **Hybrid reasoning.** A policy-as-code rule engine makes every control
  decision — **Allow / Block / Warn / Require Approval** — deterministically.
  Claude (Anthropic SDK) is used *only* to write the narrative gap analysis, and
  has an **automatic offline fallback**, so the whole system runs with **no API
  key**.
- **FastAPI + served dashboard** (Jinja2). `/docs` gives an interactive API.
- **SQLite** evidence repository (zero-setup; Postgres is the production swap).
- **Mock connectors** for ServiceNow / Jira / CI-CD / Model Registry / Data
  Catalog (live integrations are the production swap).

## Run it (GitHub Codespaces)

The repo ships a `.devcontainer`, so a Codespace installs dependencies for you.

1. Open the repo in a **GitHub Codespace**. The devcontainer runs
   `pip install -r requirements.txt` automatically.
2. Start the app:
   ```bash
   bash run.sh
   ```
3. Open the forwarded **port 8000**:
   - `/` — dashboard
   - `/docs` — interactive API (submit events here)

No API key is required. To enable Claude-authored narratives, add a Codespaces
secret named `ANTHROPIC_API_KEY` (see `.env.example`) and restart. The decision
is identical either way — it is always rule-driven.

### Run it locally (any machine with Python 3.11+)

```bash
python3 -m pip install -r requirements.txt
python3 -m uvicorn app.main:app --reload --port 8000
```

## Architecture

```
POST /events ─► Orchestrator ─► [1] Control Mapping ─► [2] Evidence Collector
                                     │                        │
                            (controls/catalog.yaml)     (mock connectors)
                                     ▼                        ▼
                        [Policy Engine: Allow/Block/Warn/Require Approval]
                                     ▼
                    [3] Gap Analysis ─► [4] Attestation ─► [5] Audit Pack
                                     ▼
                 SQLite evidence repo + hash-chained immutable audit log
                                     ▼
                     Dashboard (/) + Evidence pack (/events/{id}/pack)
```

### The five agents (`app/agents/`)

1. **Control Mapping** — maps the event to controls from the YAML catalog
   (baseline + by action / risk tier / data classification).
2. **Evidence Collector** — runs all mock connectors and links evidence to the
   controls it supports.
3. **Gap Analysis** — flags controls without valid evidence (rule-based); writes
   the narrative (Claude, or offline template).
4. **Attestation** — raises an owner attestation request for each gap.
5. **Audit Pack** — builds the scorecard + traceability matrix for export.

### Policy as code (`app/policy/`)

`rules.yaml` holds ordered rules; `engine.py` evaluates them (first match wins)
and returns the decision plus the matched rule. **The LLM never makes the
decision.** Edit `rules.yaml` to change behaviour with no code change.

### Tamper-evident audit log (`app/audit_log.py`)

Every completed pipeline appends a hash-chained entry that commits to a
`sha256` of the sealed audit snapshot. The sealed scope is intentionally limited
to the final decision, evidence, and gaps; attestations are excluded because
they are confirmed after the initial pipeline run. `GET /verify` re-walks the
chain and re-hashes current data, so any later edit to an evidence/gap/decision
row is detected.

## Standards mapping (crosswalk)

Defined in `app/controls/catalog.yaml`. Sample of the controls used:

| Control | Standard | What it asserts |
|---|---|---|
| AIMS-6.2 | ISO/IEC 42001 | AI risk / impact assessment exists and is current |
| AIMS-8.3 | ISO/IEC 42001 | Model card / system documentation maintained |
| SOC2-CC8.1 | SOC 2 | Change is authorized, tested, approved |
| SOC2-CC6.1 | SOC 2 | Logical access to data is restricted & approved |
| ISO27001-A.8.16 | ISO/IEC 27001 | Monitoring & logging captured |
| ISO27001-A.5.12 | ISO/IEC 27001 | Information is classified & handled accordingly |
| NISTAI-MAP-1.1 | NIST AI RMF | Context & intended purpose documented |
| NISTAI-MEASURE-2.1 | NIST AI RMF | System evaluated & tested before release |
| NISTAI-GOVERN-1.1 | NIST AI RMF | Policies + accountable-owner approval |

## Verify the demo

From `/docs`, `POST /events` with each sample in `sample_events/`:

1. **`require_approval.json`** → decision **Require Approval**, evidence
   collected, controls mapped, 100% coverage. Check `GET /events/1` and
   `GET /verify` (intact).
2. **`block.json`** → decision **Block** (missing model card for `MODEL-9001`);
   the traceability matrix shows the AIMS-8.3 gap and an attestation request.
3. **`allow.json`** → decision **Allow** (low-risk dev registration).
4. Open `/` — the dashboard shows all three events, decisions, and coverage.
5. Open `/events/{id}/pack` — the auditor evidence pack renders (scorecard +
   traceability matrix); "Download JSON export" gives the machine-readable pack.
6. **Tamper test:** edit one `evidence` row directly in `data/compliance.db`
   (any SQLite tool), then hit `GET /verify` — it reports `evidence_modified`
   and the dashboard shows an **integrity break**. This demonstrates the
   immutable-log control.

Or seed all three samples from a second Codespaces terminal while the app is
running:

```bash
python3 scripts/seed_events.py
```

## REST API

| Method | Path | Purpose |
|---|---|---|
| POST | `/events` | Submit a governance event; run the pipeline |
| GET | `/events/{id}` | Full stored detail (JSON) |
| GET | `/events/{id}/pack` | Evidence pack (HTML; `?format=json` to download) |
| POST | `/attestations/{id}/confirm` | Owner confirms an attestation |
| GET | `/verify` | Audit-log integrity check |
| GET | `/` | Dashboard |
| GET | `/docs` | Auto Swagger UI |

## Production swap points (deliberate PoC scope)

- **SQLite → PostgreSQL** for a multi-user, concurrent evidence repository.
- **Mock connectors → live integrations** (ServiceNow, Jira, CI/CD, model
  registry, data catalog / SIEM) behind the same `BaseConnector` interface.
- **Auth / RBAC** — none in the PoC (single-user demo); required for production.
- **Secrets** — use a managed secret store rather than environment variables.

## Project layout

```
app/
  main.py            FastAPI app: routes + dashboard + export + /verify
  schemas.py         Pydantic models (GovernanceEvent, DecisionResult, ...)
  db.py              SQLite connect + schema + snapshot helper
  audit_log.py       Hash-chained immutable log + integrity check
  orchestrator.py    Runs the 5-agent pipeline + policy engine + persistence
  llm.py             Anthropic wrapper with offline fallback
  agents/            control_mapping, evidence_collector, gap_analysis,
                     attestation, audit_pack
  policy/            engine.py + rules.yaml (policy as code)
  connectors/        base + 5 mock enterprise connectors
  controls/          catalog.yaml (controls + standards crosswalk)
  templates/         dashboard.html, audit_pack.html
  static/            style.css
sample_events/       allow.json, block.json, require_approval.json
requirements.txt · run.sh · .env.example · .devcontainer/
```
