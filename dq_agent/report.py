import sys
from datetime import datetime
from dq_agent import run_audit

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
SEVERITY_EMOJI = {"critical": "🔴", "high": "🟠", "medium": "🟡", "low": "🟢"}

def render_report(result: dict, csv_path: str) -> str:
    findings = sorted(result["findings"], key=lambda f: SEVERITY_ORDER.get(f["severity"], 9))
    score = result["health_score"]

    lines = [
        "# Data Quality Audit Report",
        "",
        f"**Dataset:** `{csv_path}`  ",
        f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M')}  ",
        f"**Health Score:** {score}/100  ",
        f"**Findings:** {len(findings)}",
        "",
        "## Findings",
        "",
        "| Severity | Column | Issue | Evidence |",
        "|---|---|---|---|",
    ]
    for f in findings:
        badge = f"{SEVERITY_EMOJI.get(f['severity'], '')} {f['severity'].upper()}"
        lines.append(f"| {badge} | `{f['column']}` | {f['issue']} | {f['evidence']} |")

    lines += ["", "## Suggested dbt Tests", ""]
    for f in findings:
        if f.get("dbt_test"):
            lines += [
                f"**{f['column']} — {f['issue']}**",
                "```yaml",
                f["dbt_test"].strip(),
                "```",
                "",
            ]
    return "\n".join(lines)

if __name__ == "__main__":
    csv_path = sys.argv[1] if len(sys.argv) > 1 else "transactions.csv"
    result = run_audit(csv_path)
    report = render_report(result, csv_path)
    with open("dq_report.md", "w") as f:
        f.write(report)
    print(f"Report written to dq_report.md — health score {result['health_score']}/100, {len(result['findings'])} findings")
