"""SKILL-GUARD-001 AC-08: the lounge's page about skills. No model is called and no window is opened."""
from __future__ import annotations

import os
from unittest.mock import patch

from baton import skills
from baton.lounge_server import classify
from baton.lounge_session import READ, WRITE
from baton.lounge_skills import SkillDesk
from tests import test_lounge_work

TEXT = "---\nname: new\n---\nWrite short notes.\n"


class DeskTests(test_lounge_work.WorkCase):
    def setUp(self):
        super().setUp()
        patcher = patch.dict(os.environ, {"BATON_HOME": str(self.tmp / "home")}); patcher.start(); self.addCleanup(patcher.stop)
        self.root, self.id = self.project("p")
        self.desk = SkillDesk(self.work)

    def files(self, folder, files):
        for name, text in files.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True); (folder / name).write_text(text)
        return folder

    def test_a_skill_goes_from_waiting_to_installed(self):
        shown = self.desk.fetch(self.id, {"folder": str(self.files(self.tmp / "from/new", {"SKILL.md": TEXT}))})
        self.assertEqual(self.work.report(self.id)["skills"], 1)
        self.assertEqual(self.work.overview()["projects"][0]["decisions"], 1)
        body = {"id": shown["id"], "answer": "approve", "token": shown["token"], "hosts": ["claude"], "exceptions": []}
        self.refused("answer_name_required", self.desk.answer, self.id, body)
        self.registry.set_answer_name("me")
        self.refused("skill_changed_since_shown", self.desk.answer, self.id, {**body, "token": "x"})
        other = self.project("other")[1]
        self.refused("skill_unknown", self.desk.answer, other, body)
        self.desk.answer(self.id, body)
        view = self.desk.view(self.id)
        self.assertEqual((view["waiting"], [(row["name"], row["state"], row["approval"]["by"]) for row in view["skills"]]), ([], [("new", "approved", "me")]))

    def test_installed_skills_are_approved_as_shown_with_named_exceptions(self):
        self.files(self.root / ".claude/skills/old", {"SKILL.md": TEXT, "a.exe": "x"})
        self.registry.set_answer_name("me")
        row = self.desk.view(self.id)["skills"][0]
        self.refused("skill_exceptions_required", self.desk.register, self.id, {"skills": {row["id"]: row["token"]}, "rules": []})
        self.files(self.root / ".claude/skills/old", {"SKILL.md": TEXT + "changed"})
        self.refused("skill_changed_since_shown", self.desk.register, self.id, {"skills": {row["id"]: row["token"]}, "rules": ["program"]})
        row = self.desk.view(self.id)["skills"][0]
        self.assertEqual(self.desk.register(self.id, {"skills": {row["id"]: row["token"]}, "rules": ["program"]}), {"approved": ["old"]})

    def test_the_workspace_of_an_open_task_is_shown_too(self):
        tree = self.files(self.tmp / "tree", {".claude/skills/made/SKILL.md": TEXT})
        store = self.task(self.root, "T1", "BLOCKED", reason="skills_not_approved")
        with store.tx() as c: c.execute("UPDATE managed_tasks SET worktree=? WHERE id='T1'", (str(tree),))
        self.assertEqual([row["name"] for row in self.desk.view(self.id)["skills"]], ["made"])

    def test_bad_requests_are_refused(self):
        self.registry.set_answer_name("me")
        for work, body in ((self.desk.fetch, {"source": 1}), (self.desk.fetch, {"other": "x"}), (self.desk.answer, {"answer": "approve"}), (self.desk.answer, {"answer": "run", "id": "x"}),
                           (self.desk.register, {"skills": {}, "rules": []}), (self.desk.register, {"skills": {"a": 1}, "rules": []}), (self.desk.register, {"skills": {"a": "b"}})):
            with self.subTest(body=body): self.refused("bad_request", work, self.id, body)

    def test_reading_needs_no_write_proof_and_answers_do(self):
        base = f"/api/projects/{self.id}/"
        self.assertEqual(classify("GET", base + "skills"), (READ, "skills"))
        for name in ("fetch", "answer", "register"):
            self.assertEqual(classify("POST", f"{base}skills-{name}"), (WRITE, "skills_" + name))
            self.assertIsNone(classify("GET", f"{base}skills-{name}"))


class PageTests(test_lounge_work.unittest.TestCase):
    def test_nothing_is_sent_before_every_exception_is_marked(self):
        page = test_lounge_work.PageTests()
        page.HARNESS = page.HARNESS.replace('"lounge-home.js"]', '"lounge-home.js", "lounge-skills.js"]')
        page.page(r"""
const bodies = [], before = respond;
const program = {rule: "program", path: "<b>a.exe</b>", line: null, detail: "", refused: true, id: "f1"};
const view = {by: "me", waiting: [{id: "w", name: "new", source: "https://github.com/a/b", version: "c", state: "waiting", token: "t", folder: "/x", files: ["SKILL.md"], findings: [program]}],
  skills: [{id: "k", name: "old", places: ["/p"], state: "unknown", token: "u", findings: [program], files: 1, approval: null},
    {id: "g", name: "fine", places: ["/q"], state: "approved", token: "v", findings: [], files: 1, approval: {source: "s", by: "me"}}]};
respond = (path, opts) => {
  if (!path.includes("/skills")) return before(path, opts);
  if (opts.method === "POST") bodies.push([path.split("/").pop(), JSON.parse(opts.body)]);
  return reply(200, path.endsWith("/skills") ? view : path.endsWith("register") ? {approved: ["old"]} : {});
};
await nodes["menu-skills"].fire("click"); await flush();
const boxes = id => all(nodes[id]).filter(e => e.type === "checkbox");
assert.ok(all(nodes["skills-waiting"]).some(e => e.children.some(c => String(c).includes("<b>a.exe</b>"))));
await find("skills-waiting", "승인하고 설치").fire("click"); await flush();
assert.equal(bodies.length, 0);
for (const box of boxes("skills-waiting").slice(0, 2)) box.checked = true;
await find("skills-waiting", "승인하고 설치").fire("click"); await flush();
assert.deepEqual(bodies.pop(), ["skills-answer", {id: "w", answer: "approve", token: "t", hosts: ["claude"], exceptions: ["f1"]}]);
await nodes["skills-register"].onclick(); await flush();
assert.equal(bodies.length, 0);
boxes("skills-unknown-list")[0].checked = true;
await nodes["skills-register"].onclick(); await flush();
assert.deepEqual(bodies.pop(), ["skills-register", {skills: {k: "u"}, rules: []}]);
assert.equal(nodes["skills-approved"].children.length, 1);
nodes["skills-source"].value = "E:\\skills\\x";
await nodes["skills-fetch"].fire("submit"); await flush();
assert.deepEqual(bodies.pop(), ["skills-fetch", {folder: "E:\\skills\\x"}]);
""")
