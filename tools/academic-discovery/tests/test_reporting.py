"""Offline batch report regression tests using fictional data only."""
import copy
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from reporting import build, compare, export, MAIN, safe


def batch(kind="phd", mode="candidate_assessment"):
    scope = {"countries": ["Denmark"], "topics": ["energy"]}
    if mode == "candidate_assessment":
        scope["candidate_revision"] = "private-revision"
    if kind == "supervisor":
        scope["roles"] = ["phd", "postdoc"]
    return {"schema_version": 3, "type": kind, "mode": mode, "verified_on": "2027-01-01",
            "scope": scope, "complete": True, "target": None if kind in {"masters", "supervisor"} else 1,
            "records": [], "institution_coverage": [coverage()], "search_coverage": [coverage()]}


def coverage():
    return {"country": "Denmark", "name": "Example University", "url": "https://example.org",
            "status": "searched", "checked_on": "2027-01-01"}


def record(data, ident, eligibility="eligible", value=0.9, status=None):
    kind, mode = data["type"], data["mode"]
    status = status or ("current" if kind == "supervisor" else "open")
    from assessment import MODELS, DEFAULTS
    models = data["scope"].get("roles", [DEFAULTS.get(kind)])
    assessments = []
    for model in models:
        a = {"schema_version": 2, "id": ident, "type": kind, "mode": mode,
             "verified": True, "hard_filters_met": True, "relevant": True, "availability": status}
        if kind == "supervisor":
            a["model"] = model
        if mode == "candidate_assessment":
            a.update(eligibility=eligibility, candidate_evidence="SECRET-CANDIDATE-DOCUMENT",
                     evidence={k:value for k in MODELS[kind][model]})
        assessments.append(a)
    return {"id": ident, "type": kind, "title": f"Example {ident}", "institution": "Example University",
            "country": "Denmark", "official_url": f"https://example.org/{ident}",
            "verified_on": "2027-01-01", "status": status, "sources": [f"https://example.org/{ident}"],
            "assessments": assessments}


class ReportingTests(unittest.TestCase):
    def test_phd_privacy_counts_duplicates(self):
        data = batch()
        good = record(data, "good")
        data["records"] = [good, copy.deepcopy(good), record(data, "REJECTED-ID", "ineligible"),
                           record(data, "PROVISIONAL-ID", value=None)]
        result = build(data)
        tables = result["tables"]
        self.assertEqual(len(tables[MAIN["phd"]]), 1)
        self.assertEqual(tables[MAIN["phd"]][0]["rank"], 1)
        self.assertEqual({r["outcome"]:r["count"] for r in tables["Outcome Counts"]},
                         {"ineligible":1,"insufficient_evidence":1,"shortlist":1})
        summary = {r["metric"]:r["value"] for r in tables["Summary Dashboard"]}
        self.assertEqual(summary["verified_relevant_unique"], 3)
        self.assertEqual(summary["duplicate_events"], 1)
        self.assertEqual(summary["run_status"], "target_met")
        for secret in ("REJECTED-ID", "PROVISIONAL-ID", "SECRET-CANDIDATE-DOCUMENT"):
            self.assertNotIn(secret, json.dumps(tables))

    def test_other_types(self):
        for kind in ("postdoc", "masters"):
            data = batch(kind)
            data["records"] = [record(data, "ok"), record(data, "maybe", "unknown")]
            if kind == "masters":
                data["records"].append(record(data, "closed", status="closed"))
            r = build(data)
            self.assertEqual(len(r["tables"][MAIN[kind]]), 1)
            self.assertEqual(len(r["tables"]["Conditional Opportunities"]), 1)
            self.assertEqual(len(r["tables"]["Reference Only"]), int(kind == "masters"))

    def test_supervisor_roles(self):
        data = batch("supervisor")
        both, one, neither = [record(data, k) for k in ("both", "one", "neither")]
        one["assessments"][1]["evidence"] = {}
        for a in neither["assessments"]:
            a["do_not_contact"] = True
        data["records"] = [both, one, neither]
        result = build(data)
        self.assertEqual(len(result["tables"][MAIN["supervisor"]]), 2)
        self.assertEqual(len(result["tables"]["Reference Only"]), 1)
        self.assertEqual(len([r for r in result["tables"]["Role Assessments"] if r["id"]=="one"]), 1)
        self.assertEqual({r["qualifying_roles"] for r in result["tables"][MAIN["supervisor"]]}, {"phd", "phd, postdoc"})

    def test_search_only_all_four(self):
        for kind in MAIN:
            data = batch(kind, "search_only")
            data["records"] = [record(data, "public")]
            r = build(data)
            self.assertNotIn("Match Analysis", r["tables"])
            self.assertNotIn("match_score", r["tables"][MAIN[kind]][0])

    def test_conflict_partial_and_comparison(self):
        data = batch()
        data["records"] = [record(data, "current"), record(data, "FORMER-PRIVATE")]
        data["records"][0]["application_status"] = "submitted"
        old = build(data)
        updated = batch()
        updated["complete"] = False
        updated["records"] = [record(updated, "current"), record(updated, "conflict")]
        duplicate = copy.deepcopy(updated["records"][1])
        duplicate["title"] = "Contradiction"
        updated["records"].append(duplicate)
        current = compare(build(updated), old)
        self.assertFalse(current["complete"])
        self.assertNotIn("FORMER-PRIVATE", json.dumps(current["tables"]))
        self.assertEqual(current["tables"][MAIN["phd"]][0]["application_status"], "submitted")
        self.assertEqual(len(current["tables"]["New Opportunities"]), 1)
        with self.assertRaises(ValueError):
            compare(old, current)

    def test_missing_coverage_and_invalid_binding(self):
        data = batch()
        data["records"] = [record(data, "public")]
        data["search_coverage"] = []
        self.assertFalse(build(data)["complete"])
        data["records"][0]["assessments"][0]["id"] = "different"
        with self.assertRaises(ValueError):
            build(data)

    def test_formula_text(self):
        for value in ("=1+1", " +SUM(A1)", "@test", "-formula", "\ttext"):
            self.assertTrue(safe(value).startswith("'"))
        self.assertEqual(safe(-5), -5)

    @unittest.skipUnless(importlib.util.find_spec("openpyxl"), "requires openpyxl")
    def test_workbook_csv_roundtrip(self):
        from openpyxl import load_workbook
        for kind in MAIN:
            data = batch(kind, "search_only")
            data["records"] = [record(data, "public")]
            data["records"][0]["title"] = "=1+1"
            with tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "report"
                export(build(data), out)
                book = load_workbook(out / f"{kind}_discovery_report.xlsx")
                try:
                    ws = book[MAIN[kind]]
                    headers = [x.value for x in ws[1]]
                    self.assertNotIn("match_score", headers)
                    self.assertEqual(ws.cell(2, headers.index("title")+1).value, "'=1+1")
                    self.assertEqual(ws.cell(2, headers.index("verified_on")+1).number_format, "yyyy-mm-dd")
                    self.assertTrue(ws.cell(2, headers.index("official_url")+1).hyperlink)
                finally:
                    book.close()
                with self.assertRaises(FileExistsError):
                    export(build(data), out)


if __name__ == "__main__":
    unittest.main()
