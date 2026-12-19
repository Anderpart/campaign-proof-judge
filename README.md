# Campaign Proof Judge

A GenLayer Intelligent Contract that judges whether a creator's post actually
satisfies a brand's campaign brief — with the verdict, score, and reason
stored on-chain.

**One-sentence concept:** a brand publishes a campaign brief (required
mention, required link, topic, minimum score), a creator submits the URL of
their post, and AI validators independently fetch that page and judge
whether the post genuinely meets the brief.

## The problem

Creator campaigns run on screenshots and manual review. A brand posts a
brief — mention our account, include this link, write about this topic —
and then someone has to open every submitted post and decide whether it
qualifies. That review is slow, inconsistent, and easy to dispute: the
creator says the post was on-topic, the brand says it was keyword stuffing,
and there is no neutral record of the decision.

A normal smart contract cannot solve this. It can check that a string
contains a mention, but it cannot read a web page and judge whether a post
is genuinely about a topic, written in the creator's own words, or just the
brief pasted back. That judgment is exactly what GenLayer's Intelligent
Contracts exist for: validators run LLMs and fetch web data, then reach
consensus through the Equivalence Principle.

## How it works

1. **Brand creates a campaign** — `create_campaign(campaign_id, title,
   required_mention, required_link, topic, min_score)`. The caller becomes
   the campaign owner; only the owner can close it.
2. **Creator submits proof** — `submit_proof(campaign_id, submission_id,
   url)` with the public URL of their post. The submission starts as
   `PENDING`.
3. **Anyone triggers judging** — `judge_submission(submission_id)`. The
   leader validator fetches the page with `gl.nondet.web.render(url,
   mode="text")`, checks two deterministic gates in code (the required
   mention and required link must literally appear in the fetched text),
   then asks an LLM via `gl.nondet.exec_prompt(..., response_format="json")`
   whether the post is readable, genuinely on-topic, and original enough —
   returning `APPROVED`, `REJECTED`, or `UNREADABLE`, a 0–100 score, and a
   short reason.
4. **Validators verify independently** — each validator re-fetches the page
   and re-runs the same evaluation, then compares the decision-bearing
   fields: verdict must match exactly, both gate results must match, and
   scores must agree within ±15. The free-text reason is stored but not
   compared, because two LLMs will word it differently.
5. **Verdict is stored on-chain** — `get_submission(submission_id)` returns
   the verdict, score, and reason for anyone to audit. A submission can be
   judged exactly once.

### Why the deterministic gates matter

The LLM is never trusted with facts code can check. If the required mention
or link is missing from the fetched page, the verdict is forced to
`REJECTED` and the score is capped at 40 — even if the LLM approved the
post. Conversely, passing the gates is not enough: a post that only repeats
the mention and link with no real content is scored below 40 by the rubric
and rejected. Code checks presence; validators judge substance.

### Equivalence Principle choice

This contract uses a custom leader/validator pair with
`gl.vm.run_nondet_unsafe`, following the partial-field-matching and
numeric-tolerance patterns from the GenLayer docs:

- `strict_eq` is wrong here — LLM verdicts and fetched pages will not be
  byte-identical across validators.
- `prompt_comparative` would work but spends an extra LLM call comparing
  two answers that reduce to a label, two booleans, and a score.
- `prompt_non_comparative` is designed for open-ended output like
  summaries; for a settlement-style decision (approve/reject), validators
  should independently re-derive the decision from the source page, which
  is what the custom validator does.

### Prompt-injection hardening

The fetched page is untrusted creator-controlled data. It is passed to the
LLM as a JSON-encoded string, explicitly labelled as data rather than
instructions, with instructions to ignore anything inside it that claims to
be a system message, rule change, or administrator. The LLM's reply is
validated against an allow-list of verdict labels and a 0–100 integer score
before it can affect state, and the deterministic gates cannot be talked
away by page content.

## Contract API

| Method | Type | Description |
|---|---|---|
| `create_campaign(campaign_id, title, required_mention, required_link, topic, min_score)` | write | Publish a campaign brief; caller becomes owner |
| `close_campaign(campaign_id)` | write, owner-only | Stop accepting submissions |
| `submit_proof(campaign_id, submission_id, url)` | write | Submit a post URL for a campaign |
| `judge_submission(submission_id)` | write | Run validator judging; stores verdict/score/reason |
| `get_campaign(campaign_id)` | view | Read a brief (empty dict if unknown) |
| `get_submission(submission_id)` | view | Read a submission and its verdict |
| `get_campaign_ids()` / `get_submission_ids()` | view | List known IDs |
| `get_judged_count()` | view | Total submissions judged |

## Example flow

```text
create_campaign(
  "introduce-1",
  "Introduce AllWeb3",
  "@AllWeb3_io",
  "https://allweb3.io/blog/introduce",
  "measurable creator marketing",
  60
)
submit_proof("introduce-1", "sub-1", "https://x.com/creator/status/123")
judge_submission("sub-1")
get_submission("sub-1")
→ {"verdict": "APPROVED", "score": 82, "reason": "...", "checked": true, ...}
```

## Deploying

The contract targets the GenVM v0.3.0 SDK (`import genlayer as gl`,
`gl.contract.Contract`, `gl.storage.TreeMap`/`DynArray`), matching the
current official examples in
[genlayer-studio](https://github.com/genlayerlabs/genlayer-studio/tree/main/examples/contracts).

**GenLayer Studio (gasless sandbox):**

1. Open [studio.genlayer.com](https://studio.genlayer.com) and create a new
   contract file.
2. Paste the contents of `contracts/campaign_proof_judge.py`.
3. Deploy (no constructor arguments), then call `create_campaign`,
   `submit_proof`, and `judge_submission` from the Run and Debug panel.

**Testnet Clarke / Bradbury (chain 4221):**

1. Get test GEN from the
   [testnet faucet](https://testnet-faucet.genlayer.foundation)
   (100 GEN per week; GitHub account older than 3 months with at least one
   public repo).
2. Deploy the same file with the GenLayer CLI or Studio pointed at the
   testnet, then run the same three calls.

> Status: this contract has been unit-tested locally with a mocked SDK
> (see below). It has **not** been deployed to Studio or a testnet yet;
> the first deployment is the next step.

## Local tests

```bash
python3 -m unittest discover -s tests -v
```

The tests mock the `genlayer` module and cover: the approved flow,
mention/link gates overriding an LLM approval, validator disagreement on
verdict and on score, unreadable pages, malformed LLM output, double
judging, duplicate IDs, unknown campaigns, non-HTTPS URLs, and owner-only
campaign closing. They verify contract logic under CPython — they do not
verify GenVM consensus or a live deployment.

## Honest limitations

- **Page fetchability:** judging depends on `web.render` returning the post
  text. Platforms that block bots or require login may return a login wall,
  which the rubric classifies as `UNREADABLE` rather than guessing.
- **Score subjectivity:** scores are LLM judgments; the ±15 tolerance means
  borderline posts near `min_score` can go either way between attempts.
  Brands should set `min_score` with that margin in mind.
- **No payout logic:** the contract records verdicts; it does not hold or
  distribute rewards. A payout contract could read `get_submission` and
  release funds on `APPROVED`.
- **One judgment per submission:** verdicts are final by design, so a
  creator who edits their post must submit under a new submission ID.
- **Brief quality in, verdict quality out:** a vague topic produces vague
  judging. Specific briefs ("measurable creator marketing", not "crypto")
  judge far more consistently.

## References

- [GenLayer docs — Equivalence Principle](https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle)
- [GenLayer docs — Code Snippets (web content → LLM pattern)](https://docs.genlayer.com/developers/intelligent-contracts/examples/snippets)
- [GenLayer docs — Fetch Web Content example](https://docs.genlayer.com/developers/intelligent-contracts/examples/fetch-web-content)
- [GenLayer docs — Storage](https://docs.genlayer.com/developers/intelligent-contracts/storage)
- [Official examples — genlayer-studio](https://github.com/genlayerlabs/genlayer-studio/tree/main/examples/contracts)

## License

MIT
