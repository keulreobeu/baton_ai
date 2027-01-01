"""SPLIT-001: the skill and the Orca plugin that suggest splitting a conversation. No model is called."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from baton import skills

ROOT = Path(__file__).parents[1]
SOURCE = ROOT / "src/baton/bundled/baton-split"
PLUGIN = ROOT / "integrations/orca-split"

# Stands in for Orca: answers the plugin's calls, sends it an event or a press, and prints what it asked for.
HARNESS = r"""
import { pathToFileURL } from 'node:url'
const [worker, path, steps] = [process.argv[2], process.argv[3], JSON.parse(process.argv[4])]
const store = {}, calls = [], logs = []
let onEvent, onChoose
const answers = (method, params) => ({
  'workspace.list': { workspaces: [{ id: 'w', path, hostId: steps.host ?? 'local' }] },
  'agents.list': { agents: steps.agents }, 'notifications.show': { delivered: true }, 'agent.launch': { terminalId: 'new' },
  'terminal.create': { terminalId: 'new' }, 'terminal.focus': { focused: true }, 'terminal.sendText': { accepted: true } })[method]
const orca = {
  storage: { get: async (key) => store[key] ?? null, set: async (key, value) => { store[key] = value } }, log: (line) => logs.push(line),
  events: { on: (_, handler) => { onEvent = handler } }, panels: { handle: (_, handler) => { onChoose = handler } },
  host: { call: async (method, params) => { if (steps.fail === method) throw new Error('refused'); calls.push([method, params]); return answers(method, params) } } }
;(await import(pathToFileURL(worker).href)).default(orca)
for (const event of steps.events) await onEvent({ workspaceListId: 'w', state: 'done', ...event })
const offers = structuredClone(store.offers ?? [])
let error = null
if (steps.press) { try { await onChoose({ id: offers[0].id, agent: offers[0].agent, text: offers[0].text, ...steps.press }) } catch (reason) { error = reason.message } }
console.log(JSON.stringify({ offers, left: store.offers ?? [], calls: calls.filter(([method]) => !method.endsWith('.list')), logs, error }))
"""
AGENT = {"terminalId": "t1", "agent": "claude", "title": "login", "sessionId": "0191aaaa-bbbb-cccc", "task": None}


class SplitTests(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.tmp = Path(held.name)
        self.folder = self.tmp / "p/.local_runtime/split"
        self.folder.mkdir(parents=True)

    def play(self, offer=None, *, agents=(AGENT,), events=({"terminalId": "t1"},), **steps):
        """Leave an offer, run the worker with these steps, and answer what it did."""
        if offer is not None:
            (self.folder / "offer.json").write_text(offer if isinstance(offer, str) else json.dumps({"kind": "handoff", "terminal": "t1", "reason": "r", "text": "목표: \"x\"\n$HOME", **offer}), encoding="utf-8")
        harness = self.tmp / "harness.mjs"
        harness.write_text(HARNESS, encoding="utf-8")
        done = subprocess.run(["node", str(harness), str(PLUGIN / "src/worker.mjs"), str(self.tmp / "p"), json.dumps({"agents": list(agents), "events": list(events), **steps})],
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def test_skill_text(self):
        text = (SOURCE / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(text.startswith("---\nname: baton-split\ndescription: "))
        for part in ("대화를 직접 나누거나 새로 열지 않는다", "답을 기다린다", "한 번만 추천한다", "헷갈리면 추천하지 않는다", "답할 사람이 없는 실행에서는",
                     "API 키, 개인 정보는 적지 않는다", "승인은 넘어가지 않는다", "폴더는 같이 쓴다", "`/branch 이름`", "`/fork`", "`.local_runtime/split/offer.json`"):
            self.assertIn(part, text)

    def test_skill_install(self):
        section = (ROOT / "README.md").read_text(encoding="utf-8").split("### 대화 나누기 추천 (SPLIT-001)")[1].split("\n### ")[0]
        self.assertIn(f"--path {SOURCE.relative_to(ROOT).as_posix()}\n", section)
        self.assertIn(f"{PLUGIN.relative_to(ROOT).as_posix()}\n", section)
        with patch.dict(os.environ, {"BATON_HOME": str(self.tmp / "gate")}):
            root = self.tmp / "p"
            shown = skills.fetch(root, folder=SOURCE)
            self.assertEqual(shown["findings"], [])
            skills.approve(shown["id"], shown["token"], ["claude", "codex", "antigravity"], "me")
            for place in (".claude", ".agents"):
                self.assertEqual((root / place / "skills/baton-split/SKILL.md").read_bytes(), (SOURCE / "SKILL.md").read_bytes())

    def test_offer_only_tells(self):
        done = self.play({})
        self.assertEqual([call[0] for call in done["calls"]], ["notifications.show"])
        self.assertEqual((done["offers"][0]["agent"], done["offers"][0]["sessionId"]), ("claude", AGENT["sessionId"]))
        self.assertFalse((self.folder / "offer.json").exists())

    def test_offers_that_are_not_taken(self):
        other = {**AGENT, "terminalId": "t2"}
        for name, offer, steps, stays in (
                ("still working", {}, {"events": [{"terminalId": "t1", "state": "working"}]}, True),
                ("another conversation's", {"terminal": "t2"}, {"agents": [AGENT, other]}, True),
                ("a closed conversation's", {"terminal": "gone"}, {}, False), ("nobody's", {"terminal": None}, {}, False),
                ("of an event without its terminal", {}, {"events": [{}]}, True),
                ("on another machine", {}, {"host": "ssh:a"}, True),
                ("a worker's", {}, {"agents": [{**AGENT, "task": {"title": "T1"}}]}, False),
                ("not an offer", "[1]", {}, False), ("broken", "{", {}, False), ("unknown kind", {"kind": "run"}, {}, False),
                ("too long", "x" * 70000, {}, False)):
            with self.subTest(name):
                done = self.play(offer, **steps)
                self.assertEqual((done["offers"], done["calls"]), ([], []))
                self.assertEqual((self.folder / "offer.json").exists(), stays)

    def test_a_link_out_of_the_workspace_is_not_followed(self):
        outside = self.tmp / "outside"
        self.folder.rename(outside)
        try: self.folder.symlink_to(outside, target_is_directory=True)
        except OSError: subprocess.run(["cmd", "/c", "mklink", "/J", str(self.folder), str(outside)], check=True, capture_output=True)
        self.assertEqual(self.play({})["offers"], [])
        self.assertTrue((outside / "offer.json").exists())

    def test_handoff_press(self):
        done = self.play({}, press={"action": "handoff", "agent": "codex", "text": "고친 글"})
        self.assertEqual(done["calls"][1:], [["agent.launch", {"workspaceId": "w", "agent": "codex", "prompt": "고친 글"}], ["terminal.focus", {"terminalId": "new"}]])
        self.assertEqual(done["left"], [])
        self.assertEqual([path.read_text(encoding="utf-8") for path in self.folder.glob("next-*.md")], ["고친 글"])

    def test_fork_press(self):
        for agent, start in (("claude", "claude --resume 0191aaaa-bbbb-cccc --fork-session"), ("codex", "codex fork 0191aaaa-bbbb-cccc")):
            with self.subTest(agent):
                done = self.play({"kind": "fork"}, agents=[{**AGENT, "agent": agent}], press={"action": "fork"})
                name = f"next-{done['offers'][0]['id']}.md"
                # Nothing a person or an AI wrote reaches the command line.
                self.assertEqual(done["calls"][1][1]["command"], f'{start} "Read .local_runtime/split/{name} and do what it says."')
                self.assertEqual((self.folder / name).read_text(encoding="utf-8"), '목표: "x"\n$HOME')
        for agent in ({**AGENT, "agent": "antigravity"}, {**AGENT, "sessionId": "a; rm -rf x"}):
            done = self.play({"kind": "fork"}, agents=[agent], press={"action": "fork"})
            self.assertEqual(([call[0] for call in done["calls"]], len(done["left"])), (["notifications.show"], 1))
            self.assertIn("포크할 수 없어요", done["error"])

    def test_stay_and_failure(self):
        done = self.play({}, press={"action": "stay"})
        self.assertEqual((done["calls"][1][0], done["calls"][1][1]["terminalId"], done["left"]), ("terminal.sendText", "t1", []))
        done = self.play({}, press={"action": "handoff"}, fail="agent.launch")
        self.assertEqual((done["error"], len(done["left"])), ("refused", 1))
