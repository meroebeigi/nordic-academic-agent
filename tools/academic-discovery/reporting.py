"""Batch reporting for reviewed version-2 assessments (private input, public-safe tables).

This is deterministic processing, not independent source verification or web discovery.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import shutil
import tempfile
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from assessment import assess
from discovery import canonical_url, iso_date, nonempty, normalize_record, prepare

MAIN = {"phd": "PhD Positions", "postdoc": "Postdoc Positions",
        "masters": "Master's Programmes", "supervisor": "Academic Supervisors & Hosts"}
COMMON = ("id", "title", "institution", "country", "official_url", "verified_on",
          "status", "deadline", "application_url", "location", "research_area",
          "funding_status", "funding_amount", "currency", "duration",
          "application_status", "submission_date", "applicant_notes")
EXTRA = {
    "phd": ("vacancy_id", "research_methods", "funding_type", "payment_basis",
            "gross_net", "tuition_coverage", "start_date"),
    "postdoc": ("vacancy_id", "vacancy_type", "contract_type", "fte", "research_methods",
                "funding_type", "payment_basis", "gross_net", "start_date"),
    "masters": ("programme_id", "degree_type", "teaching_language", "intake", "credits",
                "tuition_amount", "fee_category", "payment_basis"),
    "supervisor": ("professional_title", "department", "group", "professional_email"),
}
PERSONAL = ("eligibility", "match_score", "evidence_coverage", "priority_score",
            "priority_status", "priority_coverage")
TRACKING = ("application_status", "submission_date", "applicant_notes")
COVERAGE = ("country", "name", "url", "status", "checked_on", "query", "language",
            "limitation", "next_step")
COVERAGE_STATES = {"searched", "not_applicable", "inaccessible", "unsearched"}
PUBLIC_FAILURES = {"unverified", "out_of_scope_or_filter_unconfirmed", "not_verified_active"}
# Public facts must be deliberately provided as report-safe scalar values.
DETAILS = {
    "phd": {"Funding Analysis": ("funding_type", "amount", "currency", "payment_basis", "conditions"),
            "Application Requirements": ("requirement", "mandatory", "official_rule", "document"),
            "Supervisors": ("name", "professional_title", "group", "professional_email")},
    "postdoc": {"Compensation & Funding": ("funding_type", "amount", "currency", "payment_basis", "conditions"),
                "Application Requirements": ("requirement", "mandatory", "official_rule", "document"),
                "Research Groups & PIs": ("name", "professional_title", "group", "professional_email")},
    "masters": {"Academic Prerequisites": ("requirement", "mandatory", "official_rule", "credits"),
                "Language Requirements": ("test", "minimum", "validity", "official_rule"),
                "Scholarships": ("award_id", "name", "amount", "currency", "conditions", "deadline"),
                "Application Checklist": ("item", "mandatory", "official_rule", "deadline")},
    "supervisor": {"Research Groups & Facilities": ("group", "facility", "method", "access_conditions"),
                   "Supervision & Mentoring": ("authority", "route", "restriction"),
                   "Funding & Recruitment": ("funding_status", "recruitment_status", "route", "restriction"),
                   "Professional Contacts": ("name", "professional_title", "professional_email", "contact_route")},
}


def scalar(value):
    if value is not None and type(value) not in (str, int, float, bool):
        raise ValueError("report fields must be scalar")
    if type(value) is float and not math.isfinite(value):
        raise ValueError("nonfinite report field")
    return value


def fields(obj, names):
    return {k: scalar(obj.get(k)) for k in names}


def checked_rows(rows, run_date):
    if not isinstance(rows, list):
        raise ValueError("coverage must be a list")
    result = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("coverage entry must be an object")
        item = fields(row, COVERAGE)
        for k in ("country", "name"):
            nonempty(item[k], k)
        canonical_url(item["url"])
        if item["status"] not in COVERAGE_STATES:
            raise ValueError("invalid coverage status")
        if item["status"] != "unsearched":
            if iso_date(item["checked_on"], "checked_on") > run_date:
                raise ValueError("future coverage date")
        if item["status"] != "searched":
            nonempty(item["limitation"], "coverage limitation")
        result.append(item)
    return result


def rank_key(row, kind):
    score = row.get("match_score")
    deadline = row.get("deadline") or "unknown"
    deadline = deadline if re.fullmatch(r"\d{4}-\d{2}-\d{2}", deadline) else "9999-99-99"
    priority = row.get("priority_score")
    return ((0 if priority is not None else 1, -(priority or 0)) if kind != "phd" else ()) + (
        -(score if score is not None else -1), deadline, row["id"], row.get("role") or "")


def evaluate(data):
    result = assess(data)
    if data["type"] == "supervisor" and data.get("do_not_contact") is True and result["delivery"] == "shortlist":
        return result | {"delivery": "reference", "counts_toward_target": False,
                         "priority": None, "reason": "non_actionable_reference"}
    return result


def build(data):
    if not isinstance(data, dict) or type(data.get("schema_version")) is not int or data["schema_version"] != 3:
        raise ValueError("report input schema_version must be 3")
    kind, mode = data.get("type"), data.get("mode")
    if kind not in MAIN or mode not in {"search_only", "candidate_assessment"}:
        raise ValueError("invalid type or mode")
    run_date = iso_date(data.get("verified_on"), "verified_on")
    scope = data.get("scope")
    if not isinstance(scope, dict) or not scope:
        raise ValueError("explicit search scope required")
    countries = scope.get("countries")
    if not isinstance(countries, list) or not countries or any(not isinstance(c, str) or not c.strip() for c in countries):
        raise ValueError("scope.countries must contain selected country names")
    if len(set(countries)) != len(countries):
        raise ValueError("duplicate country in scope")
    if mode == "candidate_assessment":
        nonempty(scope.get("candidate_revision"), "private candidate evidence revision")
    roles = scope.get("roles", [])
    if kind == "supervisor" and (not isinstance(roles, list) or not roles or
                                 len(roles) != len(set(roles)) or set(roles) - {"phd", "postdoc"}):
        raise ValueError("scope.roles must specify requested supervisor goals")
    if type(data.get("complete")) is not bool:
        raise ValueError("complete must be boolean")
    target = data.get("target", None if kind in {"masters", "supervisor"} else 50)
    if target is not None and (type(target) is not int or target < 1 or kind == "masters"):
        raise ValueError("invalid target; master's discovery is comprehensive")
    institutions = checked_rows(data.get("institution_coverage", []), run_date)
    searches = checked_rows(data.get("search_coverage", []), run_date)
    records = data.get("records")
    if not isinstance(records, list):
        raise ValueError("records must be a list")
    for record in records:
        if not isinstance(record, dict):
            raise ValueError("record must be an object")
        if record.get("country") not in countries:
            raise ValueError("record country not in scope")
        if iso_date(record.get("verified_on"), "record.verified_on") > run_date:
            raise ValueError("future verification date")
        assessments = record.get("assessments")
        if not isinstance(assessments, list) or not assessments:
            raise ValueError("every record needs reviewed assessments")
        evaluated = [evaluate(a) for a in assessments]
        if any((a["id"], a["type"], a["mode"]) != (record.get("id"), kind, mode) for a in evaluated):
            raise ValueError("assessment identity, type or mode mismatch")
        if kind == "supervisor":
            if sorted(a["role"] for a in evaluated) != sorted(roles):
                raise ValueError("each requested role requires exactly one assessment")
        elif len(evaluated) != 1:
            raise ValueError("exactly one assessment required")
        if any(a.get("availability") != record.get("status") for a in assessments):
            raise ValueError("record status must match assessed availability")
        # A stale fixed deadline cannot be delivered as open.
        deadline = record.get("deadline")
        if kind in {"phd", "postdoc", "masters"} and record.get("status") == "open" and deadline not in (None, "rolling", "unknown"):
            if iso_date(deadline, "deadline") < run_date:
                raise ValueError("open record has a past deadline")
        if mode == "search_only" and any(record.get(k) is not None for k in TRACKING):
            raise ValueError("search-only reports cannot include personal tracking")
    clean = prepare({"schema_version": 1, "type": kind, "verified_on": data["verified_on"],
                     "complete": data["complete"], "scope": scope, "records": records})
    conflicts = {i for issue in clean["deduplication"]["needs_review"] for i in issue["ids"]}
    by_name = defaultdict(list)
    for record in clean["records"]:
        key = tuple(" ".join(record[k].casefold().split()) for k in ("title", "institution", "country"))
        by_name[key].append(record["id"])
    for ids in by_name.values():
        if len(ids) > 1:
            conflicts.update(ids)
    covered = {r["country"] for r in searches if r["status"] in {"searched", "inaccessible"}}
    complete = clean["complete"] and not conflicts and set(countries) <= covered and not any(
        r["status"] in {"unsearched", "inaccessible"} for r in institutions + searches)
    if kind == "masters":
        complete = complete and set(countries) <= {r["country"] for r in institutions}
    main, conditional, reference, matches, sources = [], [], [], [], []
    supporting = {name: [] for name in DETAILS[kind]}
    outcomes, country_counts = Counter(), Counter()
    verified_relevant = 0
    retained = {}
    primary_cols = tuple(k for k in COMMON if mode != "search_only" or k not in TRACKING) + EXTRA[kind]
    for record in clean["records"]:
        ident = record["id"]
        if ident in conflicts:
            continue
        results = [(a, evaluate(a)) for a in record["assessments"]]
        visible = [(a, r) for a, r in results if r["delivery"] != "excluded"]
        if any(r["reason"] not in PUBLIC_FAILURES and r["delivery"] != "reference" for _, r in results):
            verified_relevant += 1
        if not visible:
            outcomes[results[0][1]["reason"] if len(results) == 1 else "no_qualifying_role"] += 1
            continue
        sections = {"shortlist": [], "conditional": [], "reference": []}
        for a, r in visible:
            row = fields(record, primary_cols)
            row["delivery"] = r["delivery"]
            if row.get("application_url"):
                canonical_url(row["application_url"])
            if mode != "search_only":
                match, priority = r["match"] or {}, r["priority"] or {}
                row.update(eligibility=a.get("eligibility", "not_assessed"),
                           match_score=match.get("score"), evidence_coverage=match.get("coverage"),
                           priority_score=priority.get("score"), priority_status=priority.get("status"),
                           priority_coverage=priority.get("coverage"))
            if kind == "supervisor":
                row["role"] = r["role"]
            if r["delivery"] != "reference" and mode != "search_only":
                for criterion, weight in match.get("weights", {}).items():
                    matches.append({"id": ident, "role": r["role"], "delivery": r["delivery"],
                                    "model": match["model"], "criterion": criterion, "weight": weight,
                                    "alignment": a["evidence"].get(criterion),
                                    "match_score": match["score"], "evidence_coverage": match["coverage"]})
            sections[r["delivery"]].append(row)
        # One researcher per main list, even if both roles qualify. The role table
        # preserves role-specific values without disclosing rejected evidence.
        selected_set = next(k for k in ("shortlist", "conditional", "reference") if sections[k])
        chosen = sorted(sections[selected_set], key=lambda x: rank_key(x, kind))[0].copy()
        if kind == "supervisor":
            chosen["qualifying_roles"] = ", ".join(sorted(x["role"] for x in sections["shortlist"]))
        {"shortlist": main, "conditional": conditional, "reference": reference}[selected_set].append(chosen)
        outcomes[selected_set] += 1
        country_counts[(record["country"], selected_set)] += 1
        retained[ident] = chosen
        for source in record["sources"]:
            src = {"url": source} if isinstance(source, str) else source
            if src.get("verified_on") and iso_date(src["verified_on"], "source.verified_on") > run_date:
                raise ValueError("future source verification date")
            sources.append({"id": ident, "url": src["url"],
                            "verified_on": src.get("verified_on") or record["verified_on"]})
        for name, entries in record.get("report_details", {}).items():
            if name not in supporting or not isinstance(entries, list):
                raise ValueError("unknown report detail section or invalid entries")
            for item in entries:
                if not isinstance(item, dict):
                    raise ValueError("detail must be an object")
                role = item.get("role")
                if kind == "supervisor" and role not in {r["role"] for _, r in visible}:
                    continue
                detail = fields(item, DETAILS[kind][name])
                canonical_url(item.get("source_url"))
                if iso_date(item.get("verified_on"), "detail.verified_on") > run_date:
                    raise ValueError("future detail verification date")
                supporting[name].append({"id": ident, "role": role, **detail,
                                         "source_url": item["source_url"], "verified_on": item["verified_on"]})
    for rows in (main, conditional, reference):
        rows.sort(key=lambda x: rank_key(x, kind))
        for index, row in enumerate(rows, 1):
            row["rank"] = index
            d = row.get("deadline")
            if d and re.fullmatch(r"\d{4}-\d{2}-\d{2}", d):
                delta = (date.fromisoformat(d) - run_date).days
                row["deadline_days"] = delta
                row["deadline_alert"] = next((f"within {n} days" for n in (3,7,14,30) if 0 <= delta <= n), None)
    if conflicts:
        outcomes["identity_conflict"] = len(conflicts)
    counted = len(main) if kind != "masters" else None
    status = ("partial_interrupted" if not complete else "complete" if target is None else
              "target_met" if counted >= target else "justified_shortfall")
    if status == "justified_shortfall":
        nonempty(data.get("stopping_reason"), "shortfall stopping reason")
    summary = [{"metric": k, "value": v} for k, v in {
        "type": kind, "mode": mode, "verified_on": data["verified_on"], "run_status": status,
        "target": target, "target_count": counted, "raw_records": len(records),
        "duplicate_events": clean["deduplication"]["duplicate_count"],
        "verified_relevant_unique": verified_relevant, "shortlist": len(main),
        "conditional": len(conditional), "reference": len(reference),
        "distinct_outcomes": sum(outcomes.values()),
        "stopping_reason": scalar(data.get("stopping_reason"))}.items()]
    tables = {"Summary Dashboard": summary, MAIN[kind]: main, "Conditional Opportunities": conditional,
              "Reference Only": reference, "Outcome Counts": [{"outcome": k, "count": v} for k,v in sorted(outcomes.items())],
              "Country Distribution": [{"country": k[0], "delivery": k[1], "count": v} for k,v in sorted(country_counts.items())],
              "Search Coverage": searches,
              ("University Coverage" if kind in {"phd", "masters"} else "Institutional Coverage"): institutions,
              "Search Brief": [{"field": "countries", "value": ", ".join(countries)},
                               {"field": "mode", "value": mode}, {"field": "target", "value": target},
                               {"field": "roles", "value": ", ".join(roles) if kind == "supervisor" else None}],
              "Sources": sources}
    if mode != "search_only":
        tables["Match Analysis"] = matches
    if kind == "supervisor":
        tables["Role Assessments"] = []
        for record in clean["records"]:
            if record["id"] not in retained:
                continue
            for a in record["assessments"]:
                r = evaluate(a)
                if r["delivery"] == "excluded":
                    continue
                result = {"id": record["id"], "role": r["role"], "delivery": r["delivery"]}
                if mode != "search_only":
                    m, p = r["match"] or {}, r["priority"] or {}
                    result.update(match_score=m.get("score"), evidence_coverage=m.get("coverage"),
                                  priority_score=p.get("score"), priority_status=p.get("status"),
                                  priority_coverage=p.get("coverage"))
                tables["Role Assessments"].append(result)
    tables.update(supporting)
    shortlist_cols = ("rank",) + primary_cols + ("delivery", "deadline_days", "deadline_alert")
    if mode != "search_only":
        shortlist_cols += PERSONAL
    if kind == "supervisor":
        shortlist_cols += ("role", "qualifying_roles")
    columns = {name: shortlist_cols for name in (MAIN[kind], "Conditional Opportunities", "Reference Only")}
    columns.update({name: ("id", "role", *keys, "source_url", "verified_on") for name, keys in DETAILS[kind].items()})
    columns.update({"Search Coverage": COVERAGE, "University Coverage": COVERAGE, "Institutional Coverage": COVERAGE,
                    "Outcome Counts": ("outcome", "count"), "Country Distribution": ("country", "delivery", "count"),
                    "Sources": ("id", "url", "verified_on"),
                    "Match Analysis": ("id", "role", "delivery", "model", "criterion", "weight", "alignment", "match_score", "evidence_coverage")})
    return {"tables": tables, "columns": columns, "complete": complete, "scope": scope, "type": kind,
            "mode": mode, "verified_on": data["verified_on"], "retained": retained}


def compare(current, previous):
    if not previous["complete"] or any(current[k] != previous[k] for k in ("type", "mode", "scope")):
        raise ValueError("comparison requires a complete, comparable baseline")
    if current["verified_on"] < previous["verified_on"]:
        raise ValueError("current report predates baseline")
    old, new = previous["retained"], current["retained"]
    changes = []
    ignored = {"rank", "verified_on", "deadline_days", "deadline_alert", *TRACKING}
    for ident, row in new.items():
        before = old.get(ident)
        changed = [] if before is None else sorted(k for k in set(row) | set(before)
                    if k not in ignored and row.get(k) != before.get(k))
        if before is not None:
            for k in TRACKING:
                if before.get(k) is not None:
                    row[k] = before[k]
        changes.append({"id": ident, "title": row["title"], "delivery": row["delivery"],
                        "change": "new_to_prior_report" if before is None else "updated" if changed else "unchanged",
                        "changed_fields": ", ".join(changed), "official_url": row["official_url"],
                        "previous_verified_on": before.get("verified_on") if before else None,
                        "verified_on": row["verified_on"]})
    current["tables"]["New Opportunities"] = changes
    current["columns"]["New Opportunities"] = ("id", "title", "delivery", "change", "changed_fields", "official_url", "previous_verified_on", "verified_on")
    current["tables"]["Summary Dashboard"].append({
        "metric": "former_delivered_not_current" if current["complete"] else "former_delivered_not_observed_partial",
        "value": len(old.keys() - new.keys())})
    return current


def safe(value):
    # CSV and Excel must not execute externally supplied formula-like strings.
    if isinstance(value, str) and (value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n"))):
        return "'" + value
    return value


def export(report, destination):
    from openpyxl import Workbook, load_workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.utils import get_column_letter
    from openpyxl.chart import BarChart, Reference

    destination = Path(destination)
    if destination.exists():
        raise FileExistsError("choose a new output directory")
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=".report-", dir=destination.parent))
    try:
        workbook = Workbook()
        workbook.remove(workbook.active)
        manifest = {}
        for name, rows in report["tables"].items():
            columns = list(report["columns"].get(name, ())) or list(dict.fromkeys(k for row in rows for k in row))
            if not columns:
                columns = ["id"] if name != "Search Coverage" else list(COVERAGE)
            csv_name = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_") + ".csv"
            with (stage / csv_name).open("w", newline="", encoding="utf-8-sig") as file:
                writer = csv.writer(file)
                writer.writerow(columns)
                writer.writerows([safe(row.get(k)) for k in columns] for row in rows)
            ws = workbook.create_sheet(name)
            ws.append(columns)
            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="173B57")
            for row in rows:
                values = []
                for key in columns:
                    value = row.get(key)
                    if key in {"verified_on", "checked_on", "deadline", "start_date", "submission_date", "previous_verified_on"} and isinstance(value, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                        value = date.fromisoformat(value)
                    values.append(safe(value))
                ws.append(values)
                for key, cell in zip(columns, ws[ws.max_row]):
                    if isinstance(cell.value, date):
                        cell.number_format = "yyyy-mm-dd"
                    if key in {"official_url", "application_url", "source_url", "url"} and isinstance(cell.value, str):
                        canonical_url(cell.value)
                        cell.hyperlink = cell.value
                        cell.style = "Hyperlink"
                    cell.alignment = Alignment(vertical="top", wrap_text=True)
            ws.freeze_panes = "A2"
            ws.auto_filter.ref = ws.dimensions
            for index, key in enumerate(columns, 1):
                width = max([len(key)] + [len(str(row.get(key) or "")) for row in rows])
                ws.column_dimensions[get_column_letter(index)].width = min(55, max(14, width + 2))
            manifest[name] = {"csv": csv_name, "rows": len(rows), "columns": columns}
        outcomes = workbook["Outcome Counts"]
        if outcomes.max_row > 1:
            chart = BarChart()
            chart.title = "Discovery outcomes"
            chart.add_data(Reference(outcomes, min_col=2, min_row=1, max_row=outcomes.max_row), titles_from_data=True)
            chart.set_categories(Reference(outcomes, min_col=1, min_row=2, max_row=outcomes.max_row))
            chart.legend = None
            workbook["Summary Dashboard"].add_chart(chart, "D2")
        path = stage / f"{report['type']}_discovery_report.xlsx"
        workbook.save(path)
        reopened = load_workbook(path, read_only=True)
        try:
            if reopened.sheetnames != list(manifest):
                raise ValueError("workbook sheet reconciliation failed")
            for name, spec in manifest.items():
                with (stage / spec["csv"]).open(encoding="utf-8-sig", newline="") as file:
                    csv_rows = list(csv.reader(file))
                if len(csv_rows) != spec["rows"] + 1 or reopened[name].max_row != spec["rows"] + 1:
                    raise ValueError("export count reconciliation failed")
                if csv_rows[0] != spec["columns"]:
                    raise ValueError("export header reconciliation failed")
        finally:
            reopened.close()
        (stage / "manifest.json").write_text(json.dumps({"complete": report["complete"], "tables": manifest}, indent=2), encoding="utf-8")
        stage.rename(destination)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--previous", type=Path, help="explicitly requested private comparable version-3 input")
    args = parser.parse_args()
    def read(path):
        return json.loads(path.read_text(encoding="utf-8"))
    report = build(read(args.input))
    if args.previous:
        compare(report, build(read(args.previous)))
    export(report, args.output)
    print(f"Saved {report['type']} report to {args.output}")


if __name__ == "__main__":
    main()
