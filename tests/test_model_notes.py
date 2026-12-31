"""NOTES-001: model cards, what they suggest and who hears of it. No model runs and nothing is fetched."""
from contextlib import redirect_stdout
from datetime import date, timedelta
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from baton import model_notes as notes
from baton.contracts import HarnessError
from baton.managed_cli import main
from baton.routing import profile_path
from tests.test_routing import host, model

NEON = "antigravity neon-4 high"


def source(origin="alice", **more):
    return {"url": f"https://example.com/{origin.strip()}", "origin": origin, "kind": "experiment", "version": "Neon 4", "says": "for", "note": "범위를 지켰다", **more}


def card(*sources, **more):
    return {"provider": "antigravity", "model": "neon-4", "effort": "high", "role": "clarify", "version": "Neon 4", "researched": date.today().isoformat(),
            "strengths": ["지시한 범위를 지킨다"], "weaknesses": ["테스트를 덜 돌린다"], "counter": "찾지 못함",
            "sources": list(sources) or [source(), source("bob", kind="opinion")], **more}


class NotesCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(); self.addCleanup(temporary.cleanup); self.root = Path(temporary.name)
        self.bundled = profile_path(self.root).read_text(encoding="utf-8")
        self.table('[active]\nprovider = "codex"\npreset = "standard"\n[roles]\nclarify = "codex sol high normal"')
        self.support(); self.runs = {}

    def table(self, more): (self.root / "baton-routing.md").write_text(self.bundled.replace("schema = 1", "schema = 1\n" + more, 1), encoding="utf-8")

    def support(self, *more, **antigravity):
        lines = ["~~~toml", "schema = 1", "[hosts.codex]", host("pro"), "[hosts.antigravity]", host("ultra", single_model=True, **antigravity),
                 model("codex", "sol", "sol-1", "pro"), model("antigravity", "neon", "neon-4", "ultra"), *more, "~~~", ""]
        path = self.root / ".local_runtime/routing-support.md"; path.parent.mkdir(exist_ok=True); path.write_text("\n".join(lines), encoding="utf-8")

    def draft(self, *cards, ratings=()):
        path = self.root / notes.DRAFT; path.parent.mkdir(parents=True, exist_ok=True)
        with patch.object(notes, "FILE", notes.DRAFT): notes._save(self.root, {"cards": list(cards), "ratings": list(ratings)})
        return path

    def take(self, *cards):
        self.draft(*cards); return notes.accept(self.root, notes.overview(self.root)["draft"]["sha256"])

    def suggest(self):
        with patch("baton.ladder.report", lambda store: {"roles": self.runs}): return notes.suggest(self.root, None)

    def why(self):
        found = self.suggest(); self.assertEqual(found["proposals"], []); return found["held"][0]["why"]

    def ran(self, step, climbs): self.runs["clarify"] = {"runs": [{"start": step, "climbs": n, "state": "COMPLETED"} for n in climbs]}

    def refused(self, code, call):
        with self.assertRaises(HarnessError) as caught: call()
        self.assertEqual(str(caught.exception), code); return caught.exception


class CardTests(NotesCase):
    def test_a_draft_counts_only_after_the_person_takes_over_what_was_shown(self):
        table = (self.root / "baton-routing.md").read_bytes(); path = self.draft(card())
        shown = notes.overview(self.root); self.assertEqual((shown["cards"], shown["draft"]["cards"][0]["enough_sources"]), ([], True))
        self.assertEqual(self.suggest()["proposals"], [])
        path.write_text(path.read_text(encoding="utf-8").replace("덜 돌린다", "안 돌린다"), encoding="utf-8")
        self.refused("model_notes_draft_changed", lambda: notes.accept(self.root, shown["draft"]["sha256"])); self.assertFalse((self.root / notes.FILE).exists())
        self.assertFalse(notes.accept(self.root, notes.overview(self.root)["draft"]["sha256"])["table_changed"])
        shown = notes.overview(self.root); self.assertEqual((shown["cards"][0]["weaknesses"], shown["draft"]["next"]), (["테스트를 안 돌린다"], None))
        self.assertEqual((self.root / "baton-routing.md").read_bytes(), table)

    def test_a_new_card_replaces_the_same_model_and_role_and_keeps_the_rest(self):
        notes.rate(self.root, "clarify", "codex sol-1 high", "good", "설명이 짧다"); self.take(card(), card(role="diagnose-risk"))
        self.draft(card(counter="하나 있다")); self.assertEqual(notes.overview(self.root)["draft"]["replaces"], ["antigravity neon-4 clarify"])
        self.take(card(counter="하나 있다")); shown = notes.overview(self.root)
        self.assertEqual(([item["counter"] for item in shown["cards"]], len(shown["ratings"])), (["하나 있다", "찾지 못함"], 1))

    def test_a_card_that_does_not_fit_is_refused_with_its_place(self):
        tomorrow = (date.today() + timedelta(days=1)).isoformat(); bare = card(); del bare["counter"]
        for wrong, place in ((bare, "cards 1: counter"), (card(extra="x"), "cards 1: extra"), (card(role="nobody"), "cards 1"), (card(provider="mock"), "cards 1"),
                             (card(model="neon latest"), "cards 1"), (card(effort="huge"), "cards 1"), (card(researched=tomorrow), "cards 1: researched"),
                             (card(counter=" "), "cards 1: counter"), (card(weaknesses=["가" * 301]), "cards 1: weaknesses"), (card(strengths=["a\nb"]), "cards 1: strengths"),
                             (card(strengths=["~~~"]), "cards 1: strengths"), (card(source(url="http://example.com/a")), "cards 1: sources 1: url"),
                             (card(source(kind="rumor")), "cards 1: sources 1"), (card(source(says="maybe")), "cards 1: sources 1"), (card(source(compared="a b")), "cards 1: sources 1: compared"),
                             (card(sources=[]), "cards 1: sources")):
            with self.subTest(place=place):
                self.draft(wrong); self.assertEqual(self.refused("model_notes_invalid", lambda: notes.overview(self.root)).where, place)
        self.draft(card(), card()); self.refused("model_notes_repeated", lambda: notes.overview(self.root))
        for secret in ("password=hunter2secret", "someone@example.invalid"):
            self.draft(card(counter=secret)); self.refused("model_notes_sensitive", lambda: notes.overview(self.root))
        self.draft(card(counter='omits service_key: "" in examples')); self.refused("model_notes_sensitive", lambda: notes.overview(self.root))
        path = self.draft(card())
        for broken in ("~~~toml\n" * 10_000, "~~~toml\nschema = " + "1" * 5000 + "\n~~~\n"):
            path.write_text(broken, encoding="utf-8"); self.refused("model_notes_invalid", lambda: notes.overview(self.root))
        path = self.draft(card()); path.write_text("없음", encoding="utf-8"); self.refused("model_notes_invalid", lambda: notes.overview(self.root))
        path.unlink(); self.refused("model_notes_draft_missing", lambda: notes.accept(self.root, "0" * 64))

    def test_another_draft_file_is_taken_over_as_the_shown_command_says(self):
        path = self.draft(card()).rename(self.root / "my draft.md"); shown = notes.overview(self.root, str(path))["draft"]
        self.assertEqual(shown["next"], f"baton routing notes --draft {json.dumps(str(path), ensure_ascii=False)} --accept {shown['sha256']}")
        notes.accept(self.root, shown["sha256"], str(path)); self.assertEqual(len(notes.overview(self.root)["cards"]), 1)

    def test_a_rating_is_the_persons_own_and_the_newest_counts(self):
        rating = notes.rate(self.root, "clarify", NEON, "good", "논의가 잘 된다")["rating"]
        notes.rate(self.root, "clarify", NEON, "bad", "이제는 아니다"); self.assertEqual([item["verdict"] for item in notes.overview(self.root)["ratings"]], ["bad"])
        self.draft(card(), ratings=[rating]); self.refused("model_notes_draft_has_ratings", lambda: notes.overview(self.root))
        self.refused("model_notes_rating_model", lambda: notes.rate(self.root, "clarify", "neon-4", "good", "x"))
        self.refused("model_notes_invalid", lambda: notes.rate(self.root, "nobody", NEON, "good", "x"))

    def test_the_commands_show_take_over_and_suggest(self):
        def run(*arguments):
            output = io.StringIO()
            with redirect_stdout(output): self.assertEqual(main(["--state-dir", ".local_runtime/harness-managed", "routing", *arguments], workspace=self.root), 0)
            return json.loads(output.getvalue())
        self.draft(card()); run("notes", "--accept", run("notes")["draft"]["sha256"])
        run("rate", "--role", "clarify", "--model", NEON, "--verdict", "good", "--note", "논의가 잘 된다")
        self.assertEqual(run("suggest")["proposals"][0]["line"], 'clarify = "antigravity neon high normal"')


class SuggestTests(NotesCase):
    def test_two_independent_origins_and_one_test_make_a_proposal(self):
        self.take(card()); found, = self.suggest()["proposals"]
        self.assertEqual((found["section"], found["line"], found["approve"], found["now"]),
                         ("[roles]", 'clarify = "antigravity neon high normal"', "antigravity neon-4 high normal", "codex sol high normal"))
        self.assertEqual((found["cautions"], found["counter"], len(found["sources"])), (["replaces_your_choice", "compared_with_another_model"], "찾지 못함", 2))
        self.take(card(source(compared="sol-1"), source("bob"), source("carol", says="against")))
        self.assertEqual(self.suggest()["proposals"][0]["cautions"], ["replaces_your_choice", "some_disagree"])
        self.take(card(source(), source("bob"), source("maker", kind="vendor", compared="sol-1"), source("old", version="Neon 3", compared="sol-1")))
        found = self.suggest()["proposals"][0]; self.assertIn("compared_with_another_model", found["cautions"])
        self.assertEqual((found["version"], [item["counted"] for item in found["sources"]]), ("Neon 4", [True, True, False, False]))
        # The line works as it is shown.
        self.table('[active]\nprovider = "codex"\npreset = "standard"\n[roles]\n' + found["line"]); self.assertEqual(self.why(), "already_in_table")

    def test_weak_or_repeated_sources_do_not(self):
        for sources in ((source(),), (source(), source("Alice ")), (source(kind="opinion"), source("bob", kind="opinion")), (source(), source("maker", kind="vendor")),
                        (source(), source("bob", version="Neon 3")), (source(), source("bob"), source("c", says="against"), source("d", says="against"))):
            with self.subTest(sources=sources): self.take(card(*sources)); self.assertEqual(self.why(), "not_enough_sources")

    def test_an_old_card_or_an_older_version_does_not(self):
        self.take(card(researched=(date.today() - timedelta(days=60)).isoformat())); self.assertEqual(len(self.suggest()["proposals"]), 1)
        self.take(card(researched=(date.today() - timedelta(days=61)).isoformat())); self.assertEqual(self.why(), "expired")
        self.take(card()); self.support(model("antigravity", "neon", "neon-5", "ultra", released="2024-02-01")); self.assertEqual(self.why(), "newer_version")
        for other in (model("antigravity", "neon", "neon-5", "ultra", released="2099-02-01"), model("antigravity", "neon", "neon-5", "pro", released="2024-02-01")):
            self.support(other); self.assertEqual(len(self.suggest()["proposals"]), 1)  # nobody can use that one yet

    def test_only_a_model_the_subscription_can_run_is_proposed(self):
        self.take(card(model="neon-9")); self.assertEqual(self.why(), "model_not_listed")
        self.take(card(model="neon-4", effort="max")); found = {item["model"]: item["why"] for item in self.suggest()["held"]}
        self.assertEqual(found["antigravity neon-4 max"], "effort_not_supported")
        self.take(card()); self.support(overages_disabled=False); self.assertEqual(self.suggest()["proposals"], [])

    def test_the_persons_word_then_own_runs_then_reviews(self):
        self.take(card()); self.ran("codex sol-1 high", [0, 0, 0, 0]); self.assertEqual(len(self.suggest()["proposals"]), 1)
        self.ran("codex sol-1 high", [0, 0, 1, 0, 0]); self.assertEqual(self.why(), "own_runs_good_now")
        self.ran("codex sol-1 high", [1, 1, 1, 0, 0]); self.assertEqual(self.suggest()["proposals"][0]["own_runs"], {"now": 3, "model": None})
        self.ran(NEON, [1, 1, 1, 0, 0]); self.assertEqual(self.why(), "own_runs_against")
        notes.rate(self.root, "clarify", NEON, "good", "논의가 잘 된다"); self.assertEqual(self.suggest()["proposals"][0]["rating"]["verdict"], "good")
        notes.rate(self.root, "clarify", NEON, "bad", "이제는 아니다"); self.assertEqual(self.why(), "person_rated_bad")

    def test_a_good_word_for_the_present_model_holds_reviews_back(self):
        self.take(card()); notes.rate(self.root, "clarify", "codex sol-1 high", "good", "지금이 좋다")
        self.assertEqual([item["why"] for item in self.suggest()["held"]], ["already_in_table", "person_rated_current_good"])
        self.assertEqual(self.suggest()["proposals"], [])

    def test_a_model_at_its_limit_keeps_what_is_known_about_it(self):
        self.take(card()); notes.rate(self.root, "clarify", "codex sol-1 high", "good", "지금이 좋다"); path = self.root / ".local_runtime/routing-support.md"
        text = path.read_text(encoding="utf-8"); path.write_text(text.replace("quota_available = true", "quota_available = false", 1), encoding="utf-8")
        self.assertEqual([item["why"] for item in self.suggest()["held"]], ["already_in_table", "person_rated_current_good"])
        path.write_text(text.replace('id = "sol-1"', 'id = "sol-9"').replace('family = "sol"', 'family = "other"'), encoding="utf-8")
        self.assertIn("current_model_unknown", [item["why"] for item in self.suggest()["held"]])

    def test_a_reviewer_is_no_step_and_must_be_another_ai(self):
        self.take(card(role="review-final")); self.support(model("codex", "astra", "astra-1", "pro", efforts=("high", "xhigh", "max"))); self.table('[active]\nprovider = "codex"\npreset = "standard"\n[ladders]\nreview-final = ["codex sol high normal"]')
        found, = self.suggest()["proposals"]; self.assertEqual((found["section"], found["line"]), ("[roles]", 'review-final = "antigravity neon high normal"'))
        self.assertIn("reviewer_must_be_another_ai_than_the_author", found["cautions"])

    def test_a_new_first_step_drops_only_the_same_exact_model(self):
        self.support(model("codex", "sol", "sol-2", "pro", released="2024-02-01")); self.table('[ladders]\nclarify = ["codex sol high normal", "antigravity neon high normal"]')
        notes.rate(self.root, "clarify", "codex sol-1 high", "good", "옛 버전이 낫다"); found, = self.suggest()["proposals"]
        self.assertEqual(found["line"], 'clarify = ["codex sol high normal sol-1", "codex sol high normal", "antigravity neon high normal"]')

    def test_a_role_with_steps_gets_a_whole_new_list_or_none(self):
        def ladder(*steps): self.table(f'[active]\nprovider = "codex"\npreset = "standard"\n[ladders]\nclarify = {json.dumps(steps)}')
        self.take(card()); ladder("codex sol medium normal", "codex sol high normal"); found, = self.suggest()["proposals"]
        self.assertEqual((found["section"], found["line"]), ("[ladders]", 'clarify = ["antigravity neon high normal", "codex sol medium normal", "codex sol high normal"]'))
        ladder("codex sol high normal", "antigravity neon medium normal"); found, = self.suggest()["proposals"]
        self.assertIsNone(found["line"]); self.assertIn("arrange_the_steps_by_hand", found["cautions"])


class HandoverTests(NotesCase):
    ROUTING = {"approved": ["codex sol-1 high normal"]}

    def test_the_lead_hears_only_of_cards_in_use_for_the_model_a_role_gets(self):
        self.assertEqual(notes.weak_points(self.root, ["clarify"], self.ROUTING), {})
        self.take(card(), card(provider="codex", model="sol-1", weaknesses=["설명이 짧다"]))
        self.assertEqual(notes.weak_points(self.root, ["clarify", "diagnose-risk"], self.ROUTING), {"clarify": ["설명이 짧다"]})
        self.take(card(provider="codex", model="sol-1", researched=(date.today() - timedelta(days=61)).isoformat())); self.assertEqual(notes.weak_points(self.root, ["clarify"], self.ROUTING), {})
        self.take(card(provider="codex", model="sol-1"), card(provider="codex", model="sol-2", weaknesses=["느리다"])); self.support(model("codex", "sol", "sol-2", "pro", released="2024-02-01"))
        self.assertEqual(notes.weak_points(self.root, ["clarify"], self.ROUTING), {"clarify": card()["weaknesses"]})  # the approved one, not the newest
        self.assertEqual(notes.weak_points(self.root, ["clarify"], {"approved": ["codex sol-9 high normal"]}), {})
        (self.root / notes.FILE).write_text("깨진 파일", encoding="utf-8"); self.assertEqual(notes.weak_points(self.root, ["clarify"], self.ROUTING), {})

    def test_what_the_lead_hears_has_a_limit(self):
        long = ["가" * 290] * 5; self.table('[roles]\nclarify = "codex sol high normal"\ndiagnose-risk = "codex sol high normal"')
        self.take(*(card(provider="codex", model="sol-1", role=role, weaknesses=long) for role in ("clarify", "diagnose-risk")))
        self.assertEqual(list(notes.weak_points(self.root, ["clarify", "diagnose-risk"], self.ROUTING)), ["clarify"])

    def test_the_example_in_the_guide_passes_the_check(self):
        guide = notes.research_guide(self.root); self.assertIn("neon-4 (medium, high)", guide); self.assertIn("- clarify: ", guide)
        text = guide.split("```markdown\n")[1].split("```")[0].replace("아래 모델 목록의 ID", "neon-4").replace("비교한 모델의 ID", "sol-1")
        path = self.root / notes.DRAFT; path.parent.mkdir(parents=True); path.write_text(text, encoding="utf-8")
        self.assertEqual(len(notes.overview(self.root)["draft"]["cards"]), 1)


if __name__ == "__main__":
    unittest.main()
