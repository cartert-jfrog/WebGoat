#!/usr/bin/env python3
"""Summarize Maven surefire XML reports into an evidence predicate (JSON) and a markdown report.

Usage: test_results_summary.py <reports-dir> <out.json> <out.md>

Always exits 0 when reports were read, even if tests failed: failures are reported in the
output (status = "failed"), they must not fail the build. Exits 1 only if no reports exist,
which means the tests did not actually run.
"""
import glob
import json
import os
import sys
import xml.etree.ElementTree as ET

MAX_FAILURES = 200
MAX_MSG = 500


def main(reports_dir, out_json, out_md):
    files = sorted(glob.glob(os.path.join(reports_dir, "TEST-*.xml")))
    if not files:
        print(f"::error::No surefire reports found in {reports_dir}; tests did not run")
        return 1

    total = failed = errored = skipped = 0
    duration = 0.0
    failures = []
    for path in files:
        suite = ET.parse(path).getroot()
        for case in suite.iter("testcase"):
            total += 1
            duration += float(case.get("time") or 0)
            problem = case.find("failure")
            kind = "failure"
            if problem is None:
                problem = case.find("error")
                kind = "error"
            if problem is not None:
                if kind == "failure":
                    failed += 1
                else:
                    errored += 1
                failures.append({
                    "class": case.get("classname"),
                    "test": case.get("name"),
                    "kind": kind,
                    "type": problem.get("type"),
                    "message": (problem.get("message") or (problem.text or "")).strip()[:MAX_MSG],
                })
            elif case.find("skipped") is not None:
                skipped += 1

    passed = total - failed - errored - skipped
    status = "passed" if failed == 0 and errored == 0 else "failed"
    predicate = {
        "status": status,
        "tool": "maven-surefire",
        "summary": {
            "total": total,
            "passed": passed,
            "failed": failed,
            "errored": errored,
            "skipped": skipped,
            "durationSeconds": round(duration, 1),
        },
        "failures": failures[:MAX_FAILURES],
        "failuresTruncated": len(failures) > MAX_FAILURES,
        "source": {
            "repository": os.environ.get("GITHUB_REPOSITORY"),
            "commit": os.environ.get("GITHUB_SHA"),
            "runId": os.environ.get("GITHUB_RUN_ID"),
            "ref": os.environ.get("GITHUB_REF_NAME"),
        },
    }
    with open(out_json, "w") as f:
        json.dump(predicate, f, indent=2)

    lines = [
        f"# Test results: {status.upper()}",
        "",
        "| Total | Passed | Failed | Errored | Skipped | Duration (s) |",
        "|---|---|---|---|---|---|",
        f"| {total} | {passed} | {failed} | {errored} | {skipped} | {predicate['summary']['durationSeconds']} |",
    ]
    if failures:
        lines += ["", f"## Failed tests ({len(failures)})", "", "| Test | Kind | Message |", "|---|---|---|"]
        for item in failures[:MAX_FAILURES]:
            msg = item["message"].replace("|", "\\|").replace("\n", " ")
            lines.append(f"| `{item['class']}.{item['test']}` | {item['kind']} | {msg} |")
        if len(failures) > MAX_FAILURES:
            lines.append(f"\n_{len(failures) - MAX_FAILURES} more failures not shown._")
    with open(out_md, "w") as f:
        f.write("\n".join(lines) + "\n")

    print(f"Test results: {status} - total={total} passed={passed} failed={failed} errored={errored} skipped={skipped}")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))
