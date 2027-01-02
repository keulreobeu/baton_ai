"""STRUCTURE-001: the structure that fits the subscriptions, and the skill that uses it. No model is called."""
from contextlib import redirect_stdout
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from baton import group, inbox, skills
from baton.contracts import HarnessError
from baton.managed_cli import main
from baton.structure import SHAPES, overview
from tests import test_group, test_ladder, test_routing

ROOT = Path(__file__).parents[1]
SOURCE = ROOT / "src/baton/bundled/baton-work"


class StructureTests(test_routing.RoutingTests):
    """Reuses the fixture of the routing table and the support list; its own tests are removed below."""
    def plans(self, **plans):
        """The overview for these subscriptions: a plan, or a plan with other settings of its host."""
        hosts = {}
        for name, plan in plans.items():
            plan, more = plan if isinstance(plan, tuple) else (plan, {})
            hosts[name] = test_routing.host(plan, **({"single_model": True} if name == "antigravity" else {}), **more)
        self.catalog(hosts, self.newer)
        return overview(self.root)

    def test_plans(self):
        for expected, plans in {"solo": {"codex": "plus"}, "combo": {"codex": "plus", "claude": "pro", "antigravity": "pro"},
                                "power": {"codex": "plus", "claude": "max"}}.items():
            shown = self.plans(**plans)
            self.assertEqual((shown["recommended"], shown["structure"]["name"], shown["line"]), (expected, expected, f'structure = "{expected}"'))
            self.assertEqual(shown["cross_review_possible"], expected != "solo")
        for plans in ({"codex": "pro"}, {"claude": "ultra"}, {"antigravity": "ultra"}): self.assertEqual(self.plans(**plans)["recommended"], "power")

    def test_plans_left_out(self):
        shown = self.plans(claude="pro", codex=("pro", {"quota_available": False}), antigravity="free")
        self.assertEqual((shown["recommended"], shown["subscriptions"]), ("solo", {"claude": "pro"}))
        self.assertEqual(set(shown["not_counted"]), {"codex", "antigravity"})
        shown = self.plans(claude=("max", {"confirmed": "2024-01-01", "expires": "2024-01-02"}))
        self.assertEqual((shown["recommended"], shown["problem"], shown["structure"]), (None, "no_usable_subscription", None))
        self.support.write_text(f"~~~toml\nschema = 1\nmodels = []\n[hosts.codex]\n{test_routing.host('plus')}\n~~~\n", encoding="utf-8")
        self.assertEqual(overview(self.root)["recommended"], "solo")  # no model needs to be listed yet
        self.support.unlink()
        self.assertEqual(overview(self.root)["problem"], "routing_support_missing")

    def test_choice(self):
        self.assertEqual(Path(self.plans(codex="plus")["copy_from"]).name, "model-routing.md")
        self.edit('schema = 1\nstructure = "solo"')
        table = (self.root / "baton-routing.md").read_bytes()
        shown = self.plans(codex="plus", claude="max")
        self.assertEqual((shown["chosen"], shown["recommended"], shown["structure"]["name"], shown["line"], shown["copy_from"]), ("solo", "power", "solo", None, None))
        out = io.StringIO()
        with redirect_stdout(out): self.assertEqual(main(["routing", "structure"], workspace=self.root), 0)
        self.assertEqual(json.loads(out.getvalue())["chosen"], "solo")
        self.assertEqual((self.root / "baton-routing.md").read_bytes(), table)
        for wrong in ('"large"', '["solo"]', "1"):
            self.edit(f"schema = 1\nstructure = {wrong}")
            with self.assertRaisesRegex(HarnessError, "invalid_routing_structure"): overview(self.root)


class LeadTests(test_group.GroupTests):
    """Reuses the fixture of a group; its own tests are removed below."""
    def choose(self, name):
        path = self.root / "baton-routing.md"
        path.write_text(path.read_text(encoding="utf-8").replace("schema = 1", f'schema = 1\nstructure = "{name}"', 1), encoding="utf-8")

    def test_lead_asks(self):
        self.choose("combo")
        path = self.temp / "g.json"; path.write_text(json.dumps(self.request()), encoding="utf-8")
        def run(*more):
            with redirect_stdout(io.StringIO()) as out: code = main(["group", "create", "--request", str(path), *more], workspace=self.root)
            return code, json.loads(out.getvalue())
        code, refused = run()
        self.assertEqual((code, refused["error"]), (2, "group_lead_needs_agreement"))
        self.assertEqual(refused["where"], {"structure": "combo", "max_ai_runs": 40, "agree_with": "--use-lead"})
        self.assertEqual((group.names(self.store), self.log), ([], []))
        code, made = run("--use-lead"); self.assertEqual((code, made["status"]), (0, group.SPLITTING))
        self.assertEqual(run()[0], 0)  # the same request again is the group that already exists

    def test_lead_free(self):
        self.choose("solo")
        self.create(test_group.item("a"), test_group.item("b"))
        self.assertEqual(self.show()["status"], group.PLANNED)
        with self.assertRaisesRegex(HarnessError, "group_lead_needs_agreement"): group.create(self.store, self.request(group_id="H"))
        path = self.root / "baton-routing.md"
        path.write_text(path.read_text(encoding="utf-8").replace('"solo"', '"power"', 1), encoding="utf-8")
        group.create(self.store, self.request(group_id="H"))
        self.assertEqual(set(group.names(self.store)), {"G", "H"})


class SkillTests(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.tmp = Path(held.name)
        self.text = (SOURCE / "SKILL.md").read_text(encoding="utf-8")

    def test_text(self):
        self.assertTrue(self.text.startswith("---\nname: baton-work\ndescription: "))
        for part in ("`baton routing structure`", "한 번 제안하고 답을 기다린다", "대화를 통째로 붙이지 않는다", "API 키, 개인 정보는 적지 않는다", "상태를 되풀이해 조회하거나",
                     "승인은 사용자가 한다", "다른 모델로 몰래 바꾸지 않는다", "스스로 바꾸지 않는다", "이미 BATON 안에서 도는 실행이면", "`--use-lead`", "`assurance_advice`", "`baton worker --parallel 3`", "`accept_plan`", "`baton inbox --group 이름`",
                     *(f"`{name}` {shape['label']}" for name, shape in SHAPES.items())):
            self.assertIn(part, self.text)

    def test_install(self):
        section = (ROOT / "README.md").read_text(encoding="utf-8").split("### 구독 구성에 맞춰 일하기 (STRUCTURE-001)")[1].split("\n### ")[0]
        self.assertIn(f"--path {SOURCE.relative_to(ROOT).as_posix()}\n", section)
        with patch.dict(os.environ, {"BATON_HOME": str(self.tmp / "gate")}):
            (self.tmp / "p").mkdir()
            shown = skills.fetch(self.tmp / "p", folder=SOURCE)
            self.assertEqual(shown["findings"], [])
            skills.approve(shown["id"], shown["token"], ["claude", "codex", "antigravity"], "me")
            for place in (".claude", ".agents"):
                self.assertEqual((self.tmp / "p" / place / "skills/baton-work/SKILL.md").read_bytes(), (SOURCE / "SKILL.md").read_bytes())


class ReasonTests(test_ladder.LadderTests):
    """Reuses the fixture of a direct run; its own tests are removed below."""
    def test_request(self):
        request = json.loads((SOURCE / "SKILL.md").read_text(encoding="utf-8").split("```json\n")[1].split("```")[0])
        request["execution"]["routing"]["approved"] = test_ladder.APPROVED
        self.assertEqual(request["execution"]["assurance"], "standard"); request["execution"]["assurance"] = "fast"
        execution = self.store.create(request)["task"]["execution"]
        self.assertEqual((execution["assurance"], execution["ladder"][0]["model"]), ("fast", "sol-1")); self.assertNotIn("review_providers", execution)
        request["task_id"] = "IMPORTANT"; request["execution"]["assurance"] = "standard"
        self.assertEqual([entry["provider"] for entry in self.store.create(request)["task"]["execution"]["review_providers"]], ["antigravity"])

    def test_reason(self):
        for reason in ("small and clear", None):
            body = self.routed(assurance="fast", routing={"reason": reason} if reason else {}); body["task_id"] = "R" if reason else "N"
            self.assertEqual(self.go(body, [test_ladder.GOOD])[0], "REVIEW_REQUIRED")
            self.assertEqual([item["choice_reason"] for item in inbox.pending(self.store) if item["task"] == body["task_id"]], [reason])
        self.assertIn("item.choice_reason", (ROOT / "src/baton/static/dashboard.js").read_text(encoding="utf-8"))


for case, base in ((StructureTests, test_routing.RoutingTests), (LeadTests, test_group.GroupTests), (ReasonTests, test_ladder.LadderTests)):
    for name in dir(base):
        if name.startswith("test") and name not in vars(case): setattr(case, name, None)
del case, base

if __name__ == "__main__":
    unittest.main()
