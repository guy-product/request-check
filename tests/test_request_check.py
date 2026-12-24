"""No Claude calls: a stand-in answers in its place."""
from __future__ import annotations

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import request_check as rc  # noqa: E402

CITE = {"path": "src/a b.ts", "start_line": 3, "end_line": 4, "quote": "x"}
LINE = {"text": "Users can export", "citations": [CITE]}
ANSWERS = {
    "Q yes": {"verdict": "yes", "lines": [LINE]},
    "Q partly": {"verdict": "partly", "lines": [LINE]},
    "Q no": {"verdict": "no", "lines": [], "searched": [{"term": "sms", "matches": 0, "hits": []}]},
    "Q open": {"verdict": "not_in_code", "lines": []},
}


class Case(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.sha = "a" * 40
        self.asked: list[str] = []
        self.fail: set[str] = set()
        self.batches: list[str] = []

        def ask(repo, question, ref):
            self.asked.append(question)
            if question in self.fail:
                raise RuntimeError("No answer after 600 seconds")
            return {**ANSWERS[question], "question": question, "sha": ref}

        tool = SimpleNamespace(ask=ask, claude_bin=lambda: "claude")
        snap = SimpleNamespace(resolve_sha=lambda repo, ref: self.sha, ensure_snapshot=lambda *a: None, default_home=lambda: self.dir)

        self.fits: dict[str, str] = {}

        def claude(_tool, rules, entries, fields):
            self.batches.append(sorted(fields))
            if "question" in fields:
                return {e["id"]: {"question": "Q yes"} for e in entries}
            same = {"yes": "met", "partly": "part", "no": "unmet"}
            return {e["id"]: {"fit": self.fits.get(e["id"], same[e["verdict"]]), "note": "No PDF export"} for e in entries}

        for name, new in (("load_answers_tool", lambda f: (tool, snap)), ("ask_claude", claude), ("code_link", lambda r: "https://github.com/o/r")):
            m = mock.patch.object(rc, name, new)
            m.start()
            self.addCleanup(m.stop)

    def write(self, data, name="needs.json") -> Path:
        p = self.dir / name
        p.write_text(json.dumps(data), encoding="utf-8")
        return p

    def cli(self, *args) -> tuple[int, str]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = rc.main([str(a) for a in args])
        return code, out.getvalue()

    def plan(self, *questions) -> Path:
        return self.write([{"theme": f"T {q}", "accounts": 2, "quotes": [{"text": f"please {q}", "source": "Acme"}], "question": q}
                           for q in questions], "needs.plan.json")

    def results(self) -> list[dict]:
        return json.loads((self.dir / "needs.results.json").read_text(encoding="utf-8"))["requests"]

    def report(self) -> str:
        return (self.dir / "needs.report.md").read_text(encoding="utf-8")


class Run(Case):
    def test_each_verdict_goes_to_its_list_in_the_order_given(self):
        code, out = self.cli("run", self.plan("Q yes", "Q partly", "Q no", "Q open"), "--repo", self.dir)
        self.assertEqual(code, 0, out)
        self.assertIn("Build it: 1, Half there: 1, Already there: 1, Not sure: 1", out)
        rep = self.report()
        self.assertIn("| Build it | T Q no | 2 | nothing found |", rep)
        top, rep = rep.split("\n\n## ", 1)
        self.assertEqual([r.split(" | ")[1] for r in top.splitlines()[6:]], ["T Q no", "T Q partly", "T Q yes", "T Q open"])
        rep = "## " + rep
        at = [rep.index(x) for x in ("## Build it", "T Q no", "## Half there", "T Q partly", "## Already there", "T Q yes", "## Not sure", "T Q open")]
        self.assertEqual(at, sorted(at))
        self.assertIn(f"https://github.com/o/r/blob/{self.sha}/src/a%20b.ts#L3-L4", rep)
        self.assertIn("No PDF export", rep)
        self.assertIn("sms (0)", rep)
        self.assertIn('"please Q no" (Acme)', rep)

    def test_yes_with_no_line_left_is_not_sure(self):
        self.assertEqual(rc.group_of({"answer": {"verdict": "yes", "lines": []}, "fit": {"fit": "met"}}), "unsure")
        self.assertEqual(rc.group_of({"answer": {"verdict": "partly", "lines": []}}), "unsure")
        self.assertEqual(rc.group_of({"answer": {"verdict": "error"}}), "unsure")

    def test_a_rerun_asks_only_what_changed(self):
        p = self.plan("Q yes", "Q partly", "Q no")
        self.cli("run", p, "--repo", self.dir)
        self.asked.clear(), self.batches.clear()
        self.cli("run", p, "--repo", self.dir)
        self.assertEqual((self.asked, self.batches), ([], []))
        rows = json.loads(p.read_text(encoding="utf-8"))
        rows[0]["question"] = "Q open"
        self.write(rows, "needs.plan.json")
        self.cli("run", p, "--repo", self.dir)
        self.assertEqual(self.asked, ["Q open"])
        self.sha = "b" * 40
        self.asked.clear()
        self.cli("run", p, "--repo", self.dir)
        self.assertEqual(len(self.asked), 3)

    def test_the_whole_request_picks_the_list(self):
        self.fits = {"R01": "part", "R02": "met"}
        self.cli("run", self.plan("Q yes", "Q partly", "Q no", "Q open"), "--repo", self.dir)
        self.assertEqual([rc.group_of(r) for r in self.results()], ["half", "there", "build", "unsure"])
        self.assertIn("Still missing: No PDF export", self.report())
        self.assertIn("Watch out: No PDF export", self.report())

    def test_without_the_comparison_the_verdict_picks_the_list(self):
        with mock.patch.object(rc, "ask_claude", side_effect=rc.Problem("down")):
            code, out = self.cli("run", self.plan("Q yes", "Q no"), "--repo", self.dir)
        self.assertEqual(code, 0)
        self.assertIn("follow the code's verdict alone", out)
        self.assertEqual([rc.group_of(r) for r in self.results()], ["there", "build"])

    def test_a_changed_quote_is_compared_again(self):
        p = self.plan("Q yes")
        self.cli("run", p, "--repo", self.dir)
        rows = json.loads(p.read_text(encoding="utf-8"))
        rows[0]["quotes"][0]["text"] = "something else"
        self.write(rows, "needs.plan.json")
        self.asked.clear(), self.batches.clear()
        self.cli("run", p, "--repo", self.dir)
        self.assertEqual((self.asked, len(self.batches)), ([], 1))

    def test_a_failed_question_is_not_sure_and_is_asked_again(self):
        p = self.plan("Q yes", "Q no")
        self.fail = {"Q no"}
        code, out = self.cli("run", p, "--repo", self.dir)
        self.assertEqual(code, 1)
        self.assertIn("1 not answered (R02)", out)
        self.assertIn("## Not sure (1)", self.report())
        self.assertNotIn("## Build it", self.report())
        self.fail, self.asked[:] = set(), []
        self.assertEqual(self.cli("run", p, "--repo", self.dir)[0], 0)
        self.assertEqual(self.asked, ["Q no"])

    def test_a_results_file_from_elsewhere_is_one_plain_line(self):
        p = self.plan("Q yes")
        for data in ([], {}, {"requests": [1]}):
            self.write(data, "needs.results.json")
            code, out = self.cli("run", p, "--repo", self.dir)
            self.assertEqual((code, self.asked), (1, []))
            self.assertIn("was not written by this tool", out)

    def test_a_number_as_theme_is_read(self):
        self.assertEqual(rc.load_requests(self.write([{"theme": 5, "summary": 7}]), 0)[0]["theme"], "5")

    def test_a_plan_with_no_question_stops_before_any_call(self):
        code, out = self.cli("run", self.write([{"theme": "A", "summary": "s"}]), "--repo", self.dir)
        self.assertEqual((code, self.asked), (1, []))
        self.assertIn("No question for R01", out)

    def test_customer_text_cannot_change_the_report(self):
        self.write([{"theme": "A", "quotes": [{"text": "x\n# Head <img src=y> [l](http://z)"}], "question": "Q yes"}], "needs.plan.json")
        self.cli("run", self.dir / "needs.plan.json", "--repo", self.dir)
        self.assertNotIn("<img", self.report().replace("\\<img", ""))
        self.assertNotIn("\n# Head", self.report())
        self.assertIn(r"\[l\](http://z)", self.report())


    def test_the_first_line_shows_and_the_rest_is_folded(self):
        answer = {"verdict": "no", "lines": [{"text": t, "citations": [CITE]} for t in ("First", "Second")],
                  "searched": [{"term": "sms", "matches": 0}]}
        row = {"id": "R01", "theme": "A", "question": "Q", "quotes": [{"text": "one"}, {"text": "two"}], "answer": answer}
        rep = rc.report_md({"repo": "r", "sha": self.sha, "link": "", "requests": [row]})
        shown, folded = rep.split("<details>")
        self.assertIn("- What exists today: First `src/a b.ts:3`", shown)
        for x in ("Second", "sms (0)", 'Also said: "two"', "Asked of the code: Q"):
            self.assertIn(x, folded)
            self.assertNotIn(x, shown)


class Plan(Case):
    def test_plan_writes_a_question_per_request_and_keeps_edits(self):
        src = self.write([{"theme": "A", "summary": "a"}, {"theme": "B", "quotes": [{"text": "b"}]}, {"theme": "C", "summary": "c"}])
        out = self.dir / "p.plan.json"
        code, text = self.cli("plan", src, "--top", 2, "--out", out)
        self.assertEqual(code, 0, text)
        self.assertEqual([(r["id"], r["question"]) for r in json.loads(out.read_text(encoding="utf-8"))], [("R01", "Q yes"), ("R02", "Q yes")])
        code, text = self.cli("plan", src, "--out", out)
        self.assertEqual(code, 1)
        self.assertIn("--force", text)

    def test_bad_input_is_one_plain_line(self):
        for data, want in (([], "No requests"), ({}, "must hold a list"), ([{"summary": "x"}], "has no theme"),
                           ([{"theme": "x"}], "needs a summary or a quote"), ([{"theme": "x", "quotes": [{}]}], "needs a text"),
                           ([{"id": "1", "theme": "x", "summary": "s"}] * 2, "same id")):
            code, text = self.cli("plan", self.write(data))
            self.assertEqual(code, 1)
            self.assertIn(want, text)
            self.assertEqual(text.count("\n"), 1)
        self.assertIn("does not exist", self.cli("plan", self.dir / "none.json")[1])

    def test_a_pm_voice_workspace_keeps_its_ranking(self):
        item = lambda theme, kind, acct, quote: {"theme": theme, "type": kind, "account": acct, "quote": quote, "date": "2026-01-01", "summary": "s"}
        ws = self.dir / "ws"
        (ws / ".voice").mkdir(parents=True)
        (ws / ".voice" / "data.json").write_text(json.dumps({
            "themes": {"Second": {"description": "note"}}, "ranked": [{"theme": t, "accounts": 2} for t in ("Second", "Only pain", "First")],
            "items": [item("Second", "pain", "A", "p"), item("Second", "request", "A", "r1"), item("Second", "request", "A", "r2"),
                      item("Second", "request", "B", "r3"), item("Only pain", "pain", "A", "p"), item("First", "blocker", "C", "b")]}), encoding="utf-8")
        rows = rc.load_requests(ws, 20)
        self.assertEqual([r["theme"] for r in rows], ["Second", "First"])
        self.assertEqual([q["text"] for q in rows[0]["quotes"]], ["r1", "r3"])
        self.assertEqual((rows[0]["summary"], rows[1]["summary"]), ("note", "s"))
        self.assertIn("run pm-voice's build", self.cli("plan", self.dir)[1])


class Link(unittest.TestCase):
    def test_the_link_never_holds_a_login(self):
        for url, want in (("https://user:tok@github.com/o/r.git", "https://github.com/o/r"), ("git@github.com:o/r.git", "https://github.com/o/r"),
                          ("https://gitlab.com/o/r.git", ""), ("", "")):
            with mock.patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=url + "\n")):
                self.assertEqual(rc.code_link(Path(".")), want)

    def test_a_logged_out_claude_says_so_in_plain_words(self):
        tool = SimpleNamespace(launcher=lambda b: [b], claude_bin=lambda: "claude")
        out = json.dumps({"is_error": True, "duration_ms": 1, "result": "Not logged in"})
        with mock.patch.object(subprocess, "run", return_value=SimpleNamespace(stdout=out, stderr="")):
            with self.assertRaisesRegex(rc.Problem, "^Claude gave no answer: Not logged in$"):
                rc.ask_claude(tool, "", [], {})

    def test_a_missing_pm_code_answers_says_where_to_get_it(self):
        with self.assertRaisesRegex(rc.Problem, "github.com/guy-product/pm-code-answers"):
            rc.load_answers_tool("no-such-folder")


if __name__ == "__main__":
    unittest.main()
