# GrantMilestoneVerifier

A GenLayer Intelligent Contract that adjudicates grant milestones against stated acceptance criteria — a reusable primitive for grant programs, hackathon prize payouts, and milestone-based escrow.

**Live frontend:** https://argia04.github.io/genlayer-grant-milestone-verifier/
**Network:** GenLayer studionet

## Why GenLayer

Deciding whether a deliverable satisfies qualitative criteria ("ship a working contract", "document the API", "publish the research") cannot be done by deterministic code, and trusting one reviewer reintroduces centralization. This contract lets validators fetch the evidence page, judge it criterion-by-criterion with an LLM, and reach consensus via the equivalence principle: validators must agree on the verdict (`met` / `partial` / `not_met`) and on a completion score within a 25-point tolerance band.

## State machine

`pending` --evaluate--> `evaluated` --appeal (once, only if not met)--> `appealed` --evaluate--> `final`

Aggregate stats (created / evaluated / met / partial / not_met) are stored on-chain, so a grant program can gate a payout on `get_milestone(id).verdict == "met"`.

## Contract methods (`grant_milestone_verifier.py`)

| Method | Type | Description |
|---|---|---|
| `create_milestone(title, criteria, evidence_url)` | write | Registers a milestone, returns its id. Validates lengths and URL scheme. |
| `evaluate_milestone(milestone_id)` | write | Fetches evidence (`gl.nondet.web.render`), LLM-checks each criterion, stores verdict/score/confidence/met & missing criteria/reasoning. |
| `appeal_milestone(milestone_id, new_evidence_url)` | write | One-time appeal with fresh evidence when the verdict was not `met`. |
| `get_milestone(milestone_id)` | view | Full milestone record as JSON. |
| `get_stats()` | view | Aggregate counters as JSON. |

## Frontend (`index.html`)

Single-page app using `genlayer-js` (studionet) that genuinely calls the contract: deploy a fresh instance (it fetches the contract source from this repo), create a milestone, evaluate it, appeal, and read milestone/stats. No backend; a session account is generated in-browser.

## Try it

1. Open the live frontend and click **Deploy new contract**.
2. The form is prefilled with a real example (verifying the ClaimChecker repo against three criteria). Click **Create milestone**, then **Evaluate**.
3. Read the verdict with **Get milestone** / **Get stats**.

## Limitations

- Evidence must be a public URL readable as text; private repos and login-walled pages cannot be judged.
- The LLM sees the first 8,000 characters of the rendered evidence page.
- One appeal per milestone by design, to bound adjudication cost and prevent verdict shopping.
