# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

from genlayer import *
import json


class GrantMilestoneVerifier(gl.Contract):
    """Adjudicates grant milestones against stated acceptance criteria.

    A grant program registers a milestone (title, acceptance criteria and a
    public evidence URL). Anyone can then trigger evaluation: validators
    fetch the evidence page, an LLM checks it criterion-by-criterion, and
    the equivalence principle requires validators to agree on the verdict
    (met / partial / not_met) and on a completion score within a tolerance
    band. If the verdict is not "met", the grantee may appeal exactly once
    with fresh evidence, after which the milestone is re-evaluated and the
    result is final. All state transitions and aggregate stats are stored
    on-chain so a grant program can gate payouts on get_milestone().
    """

    milestones: TreeMap[str, str]
    next_id: u256
    total_evaluated: u256
    total_met: u256
    total_partial: u256
    total_not_met: u256

    def __init__(self):
        self.next_id = u256(1)
        self.total_evaluated = u256(0)
        self.total_met = u256(0)
        self.total_partial = u256(0)
        self.total_not_met = u256(0)

    def _load(self, milestone_id: str) -> dict:
        try:
            return json.loads(self.milestones[milestone_id])
        except KeyError:
            raise gl.vm.UserError(f"milestone {milestone_id} not found")

    def _save(self, milestone_id: str, record: dict):
        self.milestones[milestone_id] = json.dumps(record)

    @staticmethod
    def _validate_url(url: str):
        if not (url.startswith("http://") or url.startswith("https://")):
            raise gl.vm.UserError("evidence_url must start with http:// or https://")
        if len(url) > 500:
            raise gl.vm.UserError("evidence_url too long (max 500 chars)")

    def _adjudicate(self, title: str, criteria: str, evidence_url: str) -> dict:
        def leader_fn():
            page = gl.nondet.web.render(evidence_url, mode="text")[:8000]
            prompt = f"""You are an impartial grant-milestone auditor.

Milestone title: {title}
Acceptance criteria (all must be checked): {criteria}

Evidence page content (from {evidence_url}):
{page}

Check the evidence against EACH criterion. Base your judgment only on the
evidence shown; do not assume work that is not demonstrated.
Respond with ONLY a JSON object, no markdown, in exactly this shape:
{{"verdict": "met" | "partial" | "not_met", "score": <integer 0-100, share of criteria satisfied>, "confidence": <integer 0-100>, "met_criteria": "<semicolon-separated criteria that are satisfied, or 'none'>", "missing_criteria": "<semicolon-separated criteria not satisfied, or 'none'>", "reasoning": "<one or two sentences>"}}
Use "met" only if every criterion is satisfied, "partial" if some but not
all are satisfied, and "not_met" if essentially none are satisfied."""
            result = gl.nondet.exec_prompt(prompt, response_format="json")
            if isinstance(result, str):
                result = json.loads(result)
            verdict = str(result.get("verdict", "")).lower().strip()
            if verdict not in ("met", "partial", "not_met"):
                verdict = "not_met"
            score = max(0, min(100, int(result.get("score", 0))))
            confidence = max(0, min(100, int(result.get("confidence", 0))))
            return json.dumps({
                "verdict": verdict,
                "score": score,
                "confidence": confidence,
                "met_criteria": str(result.get("met_criteria", ""))[:1000],
                "missing_criteria": str(result.get("missing_criteria", ""))[:1000],
                "reasoning": str(result.get("reasoning", ""))[:1000],
            })

        def validator_fn(leader_result) -> bool:
            if not isinstance(leader_result, gl.vm.Return):
                return False
            try:
                leader = json.loads(leader_result.calldata)
            except Exception:
                return False
            mine = json.loads(leader_fn())
            if mine["verdict"] != leader["verdict"]:
                return False
            return abs(mine["score"] - int(leader["score"])) <= 25

        return json.loads(gl.vm.run_nondet_unsafe(leader_fn, validator_fn))

    @gl.public.write
    def create_milestone(self, title: str, criteria: str, evidence_url: str) -> str:
        if len(title.strip()) < 3 or len(title) > 200:
            raise gl.vm.UserError("title must be 3-200 chars")
        if len(criteria.strip()) < 10 or len(criteria) > 2000:
            raise gl.vm.UserError("criteria must be 10-2000 chars")
        self._validate_url(evidence_url)
        milestone_id = str(int(self.next_id))
        self.next_id = u256(int(self.next_id) + 1)
        self._save(milestone_id, {
            "id": milestone_id,
            "title": title,
            "criteria": criteria,
            "evidence_url": evidence_url,
            "status": "pending",
            "verdict": "",
            "score": 0,
            "confidence": 0,
            "met_criteria": "",
            "missing_criteria": "",
            "reasoning": "",
            "appeals_used": 0,
            "evaluations": 0,
        })
        return milestone_id

    @gl.public.write
    def evaluate_milestone(self, milestone_id: str) -> str:
        record = self._load(milestone_id)
        if record["status"] not in ("pending", "appealed"):
            raise gl.vm.UserError("milestone already evaluated; appeal first if eligible")
        outcome = self._adjudicate(record["title"], record["criteria"], record["evidence_url"])
        record.update(outcome)
        record["status"] = "final" if record["appeals_used"] > 0 else "evaluated"
        record["evaluations"] = int(record["evaluations"]) + 1
        self._save(milestone_id, record)
        self.total_evaluated = u256(int(self.total_evaluated) + 1)
        if outcome["verdict"] == "met":
            self.total_met = u256(int(self.total_met) + 1)
        elif outcome["verdict"] == "partial":
            self.total_partial = u256(int(self.total_partial) + 1)
        else:
            self.total_not_met = u256(int(self.total_not_met) + 1)
        return json.dumps(record)

    @gl.public.write
    def appeal_milestone(self, milestone_id: str, new_evidence_url: str) -> str:
        record = self._load(milestone_id)
        if record["status"] != "evaluated":
            raise gl.vm.UserError("only an evaluated milestone can be appealed")
        if record["verdict"] == "met":
            raise gl.vm.UserError("milestone already met; no appeal needed")
        if int(record["appeals_used"]) >= 1:
            raise gl.vm.UserError("appeal already used")
        self._validate_url(new_evidence_url)
        record["evidence_url"] = new_evidence_url
        record["appeals_used"] = int(record["appeals_used"]) + 1
        record["status"] = "appealed"
        self._save(milestone_id, record)
        return json.dumps(record)

    @gl.public.view
    def get_milestone(self, milestone_id: str) -> str:
        return json.dumps(self._load(milestone_id))

    @gl.public.view
    def get_stats(self) -> str:
        return json.dumps({
            "milestones_created": int(self.next_id) - 1,
            "total_evaluated": int(self.total_evaluated),
            "total_met": int(self.total_met),
            "total_partial": int(self.total_partial),
            "total_not_met": int(self.total_not_met),
        })
