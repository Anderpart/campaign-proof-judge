# Portal contribution submission text

Copy-paste ready. Only claims what is built and tested; deployment is
explicitly stated as not done yet.

---

**Title:**
Campaign Proof Judge — AI validators judge whether a creator's post meets a campaign brief

**Category:** Builder / Intelligent Contract

**Description:**

Campaign Proof Judge is a GenLayer Intelligent Contract for creator
marketing campaigns. A brand publishes a brief on-chain (required mention,
required link, topic, minimum score), a creator submits the URL of their
post, and validators independently fetch the page and judge whether the
post genuinely satisfies the brief. The verdict (APPROVED / REJECTED /
UNREADABLE), a 0–100 score, and the reason are stored on-chain for anyone
to audit.

Design highlights:

- Deterministic gates in code: the required mention and link must
  literally appear in the fetched page, or the verdict is forced to
  REJECTED — the LLM is never trusted with facts code can check.
- The LLM judges substance: whether the page is a real post, genuinely
  on-topic, and original rather than keyword stuffing.
- Custom leader/validator Equivalence Principle: validators re-fetch and
  re-judge independently, requiring an exact verdict match, matching gate
  results, and scores within ±15. The free-text reason is stored, not
  compared.
- Prompt-injection hardening: the fetched page is passed as untrusted
  JSON-encoded data, and LLM output is validated against an allow-list
  before it can affect state.

Built against the GenVM v0.3.0 SDK. Includes 12 local unit tests (mocked
SDK) covering the approved flow, gate overrides, validator disagreement,
unreadable pages, and input validation. Not yet deployed to Studio or
testnet — first deployment is the next step, and the README documents the
exact deploy flow for both.
