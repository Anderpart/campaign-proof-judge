"""Local tests for CampaignProofJudge.

These tests mock the `genlayer` SDK module so the contract logic can run
under plain CPython. They verify contract behaviour (validation, gates,
verdict storage, equivalence comparison), NOT GenVM consensus or a live
deployment.

Run from the repository root:
    python3 -m unittest discover -s tests -v
"""

import importlib.util
import pathlib
import sys
import types
import unittest


# ----------------------------------------------------------------------
# Minimal genlayer SDK mock
# ----------------------------------------------------------------------

class Address(str):
    @property
    def as_hex(self):
        return str(self)


class _Generic:
    def __class_getitem__(cls, item):
        return cls


class TreeMap(dict, _Generic):
    pass


class DynArray(list, _Generic):
    pass


class _UserError(Exception):
    pass


class _Return:
    def __init__(self, calldata):
        self.calldata = calldata


class _State:
    """Mutable knobs the tests use to steer the mocked nondet calls."""

    page_text = ""
    llm_replies = []  # queue of dicts returned by exec_prompt, in order
    sender = Address("0x1111111111111111111111111111111111111111")


STATE = _State()


def _identity_decorator(fn):
    return fn


def _prompt_comparative(fn, principle):
    """Simulate prompt_comparative: run twice, compare decision fields."""
    import json as _json
    leader = _json.loads(fn())
    mine = _json.loads(fn())
    if leader["verdict"] != mine["verdict"]:
        raise Exception("validator disagreed with leader")
    if leader["mention_ok"] != mine["mention_ok"]:
        raise Exception("validator disagreed with leader")
    if leader["link_ok"] != mine["link_ok"]:
        raise Exception("validator disagreed with leader")
    if abs(leader["score"] - mine["score"]) > 15:
        raise Exception("validator disagreed with leader")
    return _json.dumps(leader)


def _exec_prompt(prompt, response_format=None):
    import json as _json
    if not STATE.llm_replies:
        raise AssertionError("exec_prompt called with no queued reply")
    return _json.dumps(STATE.llm_replies.pop(0))


def _render(url, mode="text"):
    return STATE.page_text


def install_genlayer_mock():
    gl = types.ModuleType("genlayer")

    contract_mod = types.SimpleNamespace(Contract=object)
    storage_mod = types.SimpleNamespace(
        TreeMap=TreeMap,
        DynArray=DynArray,
        allow=_identity_decorator,
    )
    public_mod = types.SimpleNamespace(
        view=_identity_decorator,
        write=_identity_decorator,
    )
    vm_mod = types.SimpleNamespace(
        UserError=_UserError,
        Return=_Return,
    )
    eq_mod = types.SimpleNamespace(prompt_comparative=_prompt_comparative)
    nondet_mod = types.SimpleNamespace(
        exec_prompt=_exec_prompt,
        web=types.SimpleNamespace(render=_render),
    )

    gl.contract = contract_mod
    gl.TreeMap = TreeMap
    gl.DynArray = DynArray
    gl.storage = storage_mod
    gl.public = public_mod
    gl.vm = vm_mod
    gl.eq_principle = eq_mod
    gl.nondet = nondet_mod
    class _Message:
        @property
        def sender_address(self):
            return STATE.sender

    gl.message = _Message()

    types_mod = types.ModuleType("genlayer.types")
    types_mod.Address = Address
    types_mod.u256 = int
    types_mod.__all__ = ["Address", "u256"]

    storage_pkg = types.ModuleType("genlayer.storage")
    storage_pkg.TreeMap = TreeMap
    storage_pkg.DynArray = DynArray

    sys.modules["genlayer"] = gl
    sys.modules["genlayer.types"] = types_mod
    sys.modules["genlayer.storage"] = storage_pkg
    return gl


install_genlayer_mock()

CONTRACT_PATH = (
    pathlib.Path(__file__).resolve().parent.parent
    / "contracts"
    / "campaign_proof_judge.py"
)
spec = importlib.util.spec_from_file_location("campaign_proof_judge", CONTRACT_PATH)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
CampaignProofJudge = module.CampaignProofJudge
UserError = module.gl.vm.UserError

BRAND = Address("0x1111111111111111111111111111111111111111")
CREATOR = Address("0x2222222222222222222222222222222222222222")

GOOD_PAGE = (
    "Trying the new @AllWeb3_io creator portal this week. "
    "What I like is that campaign results are measurable instead of "
    "screenshot-based. Details: https://allweb3.io/blog/introduce "
    "Curious how other creators prove their work."
)


class CampaignProofJudgeTest(unittest.TestCase):
    def setUp(self):
        STATE.page_text = GOOD_PAGE
        STATE.llm_replies = []
        STATE.sender = BRAND
        self.judge = CampaignProofJudge()
        # Storage containers are zero-initialized by GenVM on-chain;
        # initialize them explicitly under the mock.
        self.judge.campaigns = TreeMap()
        self.judge.submissions = TreeMap()
        self.judge.create_campaign(
            "introduce-1",
            "Introduce AllWeb3",
            "@AllWeb3_io",
            "https://allweb3.io/blog/introduce",
            "measurable creator marketing",
            60,
        )
        STATE.sender = CREATOR
        self.judge.submit_proof(
            "introduce-1", "sub-1", "https://x.com/creator/status/123"
        )

    def queue_verdicts(self, *verdicts):
        STATE.llm_replies = list(verdicts)

    def test_approved_flow_stores_verdict(self):
        self.queue_verdicts(
            {"verdict": "APPROVED", "score": 82, "reason": "On topic and original."},
            {"verdict": "APPROVED", "score": 78, "reason": "Clear, genuine post."},
        )
        self.judge.judge_submission("sub-1")
        result = self.judge.get_submission("sub-1")
        self.assertEqual(result["verdict"], "APPROVED")
        self.assertEqual(result["score"], 82)
        self.assertTrue(result["checked"])
        self.assertEqual(self.judge.get_judged_count(), 1)

    def test_missing_mention_gate_overrides_llm_approval(self):
        STATE.page_text = (
            "Great post about measurable creator marketing, "
            "see https://allweb3.io/blog/introduce for details."
        )
        self.queue_verdicts(
            {"verdict": "APPROVED", "score": 90, "reason": "Excellent post."},
            {"verdict": "APPROVED", "score": 88, "reason": "Excellent post."},
        )
        self.judge.judge_submission("sub-1")
        result = self.judge.get_submission("sub-1")
        self.assertEqual(result["verdict"], "REJECTED")
        self.assertLessEqual(result["score"], 40)
        self.assertIn("required mention", result["reason"])

    def test_missing_link_gate_overrides_llm_approval(self):
        STATE.page_text = (
            "@AllWeb3_io has a creator portal for measurable marketing. "
            "No link here though."
        )
        self.queue_verdicts(
            {"verdict": "APPROVED", "score": 85, "reason": "Good."},
            {"verdict": "APPROVED", "score": 84, "reason": "Good."},
        )
        self.judge.judge_submission("sub-1")
        result = self.judge.get_submission("sub-1")
        self.assertEqual(result["verdict"], "REJECTED")
        self.assertIn("required link", result["reason"])

    def test_validator_score_disagreement_blocks_consensus(self):
        self.queue_verdicts(
            {"verdict": "APPROVED", "score": 95, "reason": "Superb."},
            {"verdict": "APPROVED", "score": 60, "reason": "Barely passes."},
        )
        with self.assertRaises(Exception):
            self.judge.judge_submission("sub-1")
        self.assertFalse(self.judge.get_submission("sub-1")["checked"])

    def test_validator_verdict_disagreement_blocks_consensus(self):
        self.queue_verdicts(
            {"verdict": "APPROVED", "score": 80, "reason": "On topic."},
            {"verdict": "REJECTED", "score": 30, "reason": "Keyword stuffing."},
        )
        with self.assertRaises(Exception):
            self.judge.judge_submission("sub-1")

    def test_unreadable_page(self):
        STATE.page_text = "Log in to continue. Sign up for an account."
        self.queue_verdicts(
            {"verdict": "UNREADABLE", "score": 0, "reason": "Login wall."},
            {"verdict": "UNREADABLE", "score": 0, "reason": "Login wall."},
        )
        self.judge.judge_submission("sub-1")
        self.assertEqual(self.judge.get_submission("sub-1")["verdict"], "UNREADABLE")

    def test_malformed_llm_verdict_rejected(self):
        self.queue_verdicts(
            {"verdict": "MAYBE", "score": 50, "reason": "Unsure."},
        )
        with self.assertRaises(UserError):
            self.judge.judge_submission("sub-1")

    def test_double_judging_rejected(self):
        self.queue_verdicts(
            {"verdict": "APPROVED", "score": 82, "reason": "Good."},
            {"verdict": "APPROVED", "score": 80, "reason": "Good."},
        )
        self.judge.judge_submission("sub-1")
        with self.assertRaises(UserError):
            self.judge.judge_submission("sub-1")

    def test_duplicate_campaign_and_submission_rejected(self):
        STATE.sender = BRAND
        with self.assertRaises(UserError):
            self.judge.create_campaign(
                "introduce-1", "Dup", "@x", "https://x.io", "topic", 50
            )
        with self.assertRaises(UserError):
            self.judge.submit_proof(
                "introduce-1", "sub-1", "https://x.com/a/status/9"
            )

    def test_unknown_campaign_and_bad_url_rejected(self):
        with self.assertRaises(UserError):
            self.judge.submit_proof("nope", "sub-2", "https://x.com/a/status/9")
        with self.assertRaises(UserError):
            self.judge.submit_proof(
                "introduce-1", "sub-3", "http://x.com/a/status/9"
            )

    def test_only_owner_can_close_and_closed_campaign_rejects_submissions(self):
        STATE.sender = CREATOR
        with self.assertRaises(UserError):
            self.judge.close_campaign("introduce-1")
        STATE.sender = BRAND
        self.judge.close_campaign("introduce-1")
        self.assertFalse(self.judge.get_campaign("introduce-1")["active"])
        with self.assertRaises(UserError):
            self.judge.submit_proof(
                "introduce-1", "sub-4", "https://x.com/a/status/10"
            )

    def test_views_for_unknown_ids(self):
        self.assertEqual(self.judge.get_campaign("nope"), {})
        self.assertEqual(self.judge.get_submission("nope"), {})
        self.assertEqual(self.judge.get_campaign_ids(), {"ids": ["introduce-1"]})
        self.assertEqual(self.judge.get_submission_ids(), {"ids": ["sub-1"]})


if __name__ == "__main__":
    unittest.main()
