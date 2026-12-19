Portal contribution submission text
Copy-paste ready. Only claims what is built, tested, and deployed in Studio.

Title:
Campaign Proof Judge — AI validators judge whether a creator's post meets a campaign brief
Category: Builder / Intelligent Contract
Description:
Campaign Proof Judge is a GenLayer Intelligent Contract for creator
marketing campaigns. A brand publishes a brief on-chain (required mention,
required link, topic, minimum score), a creator submits the URL of their
post, and validators independently fetch the page and judge whether the
post genuinely satisfies the brief. The verdict (APPROVED / REJECTED /
UNREADABLE), a 0–100 score, and the reason are stored on-chain for anyone
to audit.
Design highlights:
Deterministic gates in code: the required mention and link must
  literally appear in the fetched page, or the verdict is forced to
  REJECTED — the LLM is never trusted with facts code can check.
The LLM judges substance: whether the page is a real post, genuinely
  on-topic, and original rather than keyword stuffing.
Equivalence via prompt_comparative: each validator re-fetches and
  re-judges independently, and the comparative principle requires an exact
  verdict match, matching gate results, and scores within ±15. The
  free-text reason is stored, not compared.
Prompt-injection hardening: the fetched page is passed as untrusted
  JSON-encoded data, and LLM output is validated against an allow-list
  before it can affect state.
Built against the GenVM v0.4.0 SDK. Includes 12 local unit tests (mocked
SDK) covering the approved flow, gate overrides, validator disagreement,
unreadable pages, and input validation.
Deployed and exercised in GenLayer Studio at
0xE41d7A298DE3DE5444a1c8617F3AED18f1B7A4c7: a demo campaign was created, a
proof URL submitted, and judge_submission reached consensus, storing the
verdict, score, and reason on-chain. Testnet deployment is the next step,
and the README documents the exact deploy flow.
