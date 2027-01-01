#!/usr/bin/env python3
"""Validate all existing JSON data files against scripts/gen/schemas/*.json."""

import json
import sys
from pathlib import Path
from jsonschema import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
BLOB = ROOT / "assets" / "blob"
SCHEMAS = Path(__file__).resolve().parent / "schemas"


def load_validator(schema_name: str) -> Draft202012Validator:
    schema_path = SCHEMAS / f"{schema_name}.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema)


def validate_files(label: str, schema_name: str, paths: list[Path]) -> tuple[int, int]:
    validator = load_validator(schema_name)
    ok = 0
    failed = 0
    for p in paths:
        data = json.loads(p.read_text(encoding="utf-8"))
        errors = sorted(validator.iter_errors(data), key=lambda e: list(e.path))
        if not errors:
            ok += 1
        else:
            failed += 1
            print(f"[FAIL] {label} :: {p.relative_to(ROOT)} ({len(errors)} error(s))")
            for err in errors[:5]:
                loc = ".".join(str(x) for x in err.absolute_path) or "$"
                print(f"       at {loc}: {err.message[:200]}")
    status = "PASS" if failed == 0 else "FAIL"
    print(f"[{status}] {label:22s} schema={schema_name + '.json':16s} {ok}/{len(paths)} valid")
    return ok, failed


def main() -> int:
    total_ok = 0
    total_fail = 0

    targets: list[tuple[str, str, list[Path]]] = [
        ("briefs", "briefs", sorted((DATA / "briefs").glob("*.json"))),
        ("dcharts", "dcharts", sorted((DATA / "dcharts").glob("*.json"))),
        ("weekly", "weekly", sorted((DATA / "weekly").glob("*.json"))),
        ("issues (meta)", "issue_meta", sorted((DATA / "issues").glob("*.json"))),
        ("specials", "specials", sorted((DATA / "specials").glob("*.json"))),
        ("sitedata", "sitedata", sorted((DATA / "sitedata").glob("*.json"))),
        ("charts", "charts", sorted((DATA / "charts").glob("*.json"))),
    ]

    # Resolve issue contentAsset blobs
    issue_blobs: list[Path] = []
    for meta_path in sorted((DATA / "issues").glob("*.json")):
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        asset_id = meta.get("contentAsset", "")
        cand = BLOB / f"{asset_id}.json"
        if not cand.exists():
            cand = BLOB / asset_id
        if not cand.exists():
            print(f"[FAIL] issue blob missing for {meta_path.name}: {asset_id}")
            total_fail += 1
        else:
            issue_blobs.append(cand)
    targets.insert(4, ("issues (contentAsset)", "issue", issue_blobs))

    if (DATA / "plans").exists():
        plan_paths = [
            p for p in sorted((DATA / "plans").glob("*.json"))
            if not p.name.endswith(".charts.json")
        ]
        targets.append(("plans", "plan", plan_paths))

    if (DATA / "reports").exists():
        targets.append(("reports", "reports", sorted((DATA / "reports").glob("*.json"))))

    if (DATA / "plans/2027-01-02.json").is_file():
        import unittest
        sys.path.insert(0, str(ROOT))
        from scripts.gen import test_issue11_review
        suite = unittest.defaultTestLoader.loadTestsFromModule(test_issue11_review)
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        if not result.wasSuccessful():
            return 1
        print(f"[PASS] issue 11 preflight {result.testsRun} checks (read-only)")
        reviewed_path = DATA / "plans/2027-01-02.charts.json"
        if reviewed_path.exists() and json.loads(reviewed_path.read_text("utf-8")).get("mappingVersion") == 1:
            chart_suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_reviewed_precharts.py")
            chart_result = unittest.TextTestRunner(verbosity=2).run(chart_suite)
            if not chart_result.wasSuccessful() or not chart_result.testsRun:
                return 1
            print(f"[PASS] issue 11 reviewed precharts {chart_result.testsRun} checks")

    # Also validate the non-JSON sources used to assemble the next meeting.
    if (DATA / "plans/TOPIC_POOL.md").is_file():
        sys.path.insert(0, str(ROOT))
        from scripts.gen.common import load_spec, next_issue_no
        from scripts.gen.meeting_materials import load_materials
        materials = load_materials(next_issue_no(), load_spec("course_outline"))
        for brief in materials.summary["briefs"]:
            print(f"[PASS] brief #{brief['number']} {brief['status']} "
                  f"figures={len(brief['figures'])} sources={brief['sourceCount']}")

    for label, schema_name, paths in targets:
        ok, fail = validate_files(label, schema_name, paths)
        total_ok += ok
        total_fail += fail

    print("-" * 72)
    print(f"TOTAL: {total_ok} passed, {total_fail} failed")
    return 0 if total_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
