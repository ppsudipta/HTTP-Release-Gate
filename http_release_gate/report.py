"""Render local, self-contained CI evidence. No response content or endpoint names."""
from html import escape


def decision_label(report: dict) -> str:
    if report.get("enforced", True):
        return report["decision"].upper()
    return "WOULD BLOCK" if report["decision"] == "block" else "PASS (report-only)"


_HINTS = {
    "invalid_json": "Invalid JSON. Check for a login page or proxy error.",
    "content_type_mismatch": "Unexpected or missing Content-Type. Check response serialization.",
    "missing_header": "Required response header missing. Check application and proxy configuration.",
    "duplicate_header": "Multiple copies of the response header. Check application and proxy configuration.",
    "invalid_header": "Expected a printable ASCII response header value of at most 8192 bytes.",
    "missing_key": "Required JSON key missing. Check the response structure and key path.",
    "type_mismatch": "A JSON field has the wrong type. Check the API contract.",
    "value_mismatch": "Unexpected JSON value or type. Check the API contract and test data.",
    "not_an_array": "Expected a JSON array. Check the field type.",
    "truncated_body": "Incomplete response. Check the server and Content-Length.",
    "body_too_large": "Response exceeded the size limit. Check pagination.",
    "deadline_exceeded": "Attempt exceeded its deadline. Check for slow headers or a trickling body.",
    "transport_error": "Connection failed. Check service startup, TLS and timeouts.",
}


def failure_hints(report: dict) -> list[str]:
    """Use only outcome codes, counts and numeric limits. Never echo payloads or keys."""
    hints = []
    for code, count in sorted(report["outcomes"].items(), key=lambda item: (-item[1], item[0])):
        if code == "items_out_of_range" and "array_bounds" in report:
            bounds = report["array_bounds"]
            low, high = bounds["failed_min"], bounds["failed_max"]
            actual = str(low) if low == high else f"{low} to {high}"
            limits = []
            if bounds["min_items"] is not None:
                limits.append(f"at least {bounds['min_items']}")
            if bounds["max_items"] is not None:
                limits.append(f"at most {bounds['max_items']}")
            hint = (f"Expected array length {' and '.join(limits)}, observed {actual}. "
                    "Check filters and test data.")
        elif code.startswith("http_"):
            hint = f"Unexpected HTTP {code[5:]}. Check the route and expected status."
        elif code in _HINTS:
            if code == "transport_error" and count == report["samples"]:
                continue  # Already explained with the port below.
            hint = _HINTS[code]
        else:
            continue
        hints.append(f"{count}/{report['samples']} requests: {hint}")
        if len(hints) == 3:
            break
    return hints


def percent(sample):
    pct = sample["success_pct"]
    return "Skipped" if pct is None else f"{pct:g}%"


def latency(sample):
    if sample["p95_ms"] is None:
        return "Skipped"
    value = sample["p95_ms"]
    limit = sample["max_p95_ms"]
    measured = f"{value:.2f}"
    if limit is None:
        return f"{measured} ms"
    if sample["latency_exceeded"] and float(measured) <= limit:
        measured = f"{value:.6f}"
    return f"{measured} ms (limit {limit} ms)"


def warm_up_summary(report):
    warm = report["warm_up"]
    if not warm["completed"]:
        return "skipped"
    return (f"{warm['outcomes'].get('ok', 0)}/{warm['requested']} successful, "
            f"first {warm['durations_ms'][0]:.2f} ms, not in the statistics")


def readiness_summary(outcome: str, attempts: int) -> str:
    """The readiness of a suite: its outcome code and the number of attempts, never a route or a time."""
    count = f"{attempts} attempt{'s' if attempts > 1 else ''}"
    if outcome == "ok":
        return f"Readiness ok after {count}."
    return f"Readiness failed after {count} ({outcome}). No endpoint was measured."


def explain(report):
    baseline = report.get("baseline")
    if baseline and baseline["decision"] != "pass":
        return "Baseline failed its own check. " + explain(baseline)
    if report["ready"] not in ("ok", "skipped"):
        if report["ready"] == "transport_error":
            target = f"port {report['port']}" if report.get("port") else "the service"
            return f"Could not connect to {target}. Is your app running? Readiness failed (transport_error)."
        return f"Readiness failed ({report['ready']}). Work requests were skipped for this build."
    if report.get("reason") == "warm_up_failed":
        warm = report["warm_up"]
        failure = next(code for code in warm["outcomes"] if code != "ok")
        cause = f"Warm-up request {warm['completed']} of {warm['requested']} failed ({failure}). "
        if failure == "transport_error":
            target = f"port {report['port']}" if report.get("port") else "the service"
            cause = f"Could not connect to {target}. Is your app running? " + cause
        return cause + "Measured requests were skipped for this build."
    if report["decision"] == "pass":
        return "The candidate met all configured limits."
    if report.get("reason") == "p95_increase":
        return (f"p95 increased by {report['p95_delta_ms']} ms. "
                f"The allowed increase is {report['max_p95_increase_ms']} ms.")
    if report.get("reason") == "drop":
        return (f"Success fell by {report['drop_pp']:g} percentage points. "
                f"The allowed drop is {report['max_drop_pp']} points.")
    reasons = []
    if report.get("early_stopped"):
        reasons.append(
            f"Stopped early after {report['completed_samples']} of "
            f"{report['requested_samples']} samples: success could no longer reach "
            f"{report['minimum_pct']}%, so {report['skipped_samples']} samples were "
            "skipped and the statistics are partial."
        )
    if report["samples"] > 0 and report["outcomes"].get("transport_error") == report["samples"]:
        target = f"port {report['port']}" if report.get("port") else "the service"
        reasons.append(f"Could not connect to {target}. Is your app running?")
    if report.get("p99_exceeded"):
        reasons.append(f"p99 was {report['p99_ms']} ms, above {report['max_p99_ms']} ms.")
    if report.get("error_budget_exceeded"):
        failed = report["samples"] - report["outcomes"].get("ok", 0)
        reasons.append(
            f"Error rate exceeded {report['max_error_pct']}% before rounding "
            f"(observed {report['error_pct']:g}%, {failed}/{report['samples']} requests)."
        )
    elif ("max_error_pct" not in report and not report.get("early_stopped")
            and report["outcomes"].get("ok", 0) * 100 < report["minimum_pct"] * report["samples"]):
        reasons.append(f"Success was {percent(report)}, below the required {report['minimum_pct']}%.")
    if report.get("drift"):
        reasons.append("Response shape drift: " + "; ".join(report["drift"][:5]) + ".")
    if report["latency_exceeded"]:
        reasons.append(f"Work requests exceeded the p95 budget at {latency(report)}.")
    reasons.extend(failure_hints(report))
    return " ".join(reasons)


def card(name, sample):
    failed = {item["request"]: item["outcome"] for item in sample["failures"]}
    limit = sample["max_p95_ms"]
    cells = []
    rows = []
    for index in range(1, sample["samples"] + 1):
        label = escape(failed.get(index, "ok"))
        elapsed = sample["durations_ms"][index - 1]
        over = limit is not None and elapsed > limit
        classes = " ".join(c for c, flag in [("bad", index in failed), ("slow", over)] if flag)
        cells.append(f'<li class="{classes}" title="Request {index} · {label} · {elapsed:.3f} ms">{index}</li>')
        if limit is None:
            over_text = "No limit"
        elif over:
            over_text = "Yes"
        else:
            over_text = "No"
        row_class = " ".join(c for c, flag in [("bad-row", index in failed), ("slow-row", over)] if flag)
        cls_attr = f' class="{row_class}"' if row_class else ""
        rows.append(
            f"<tr{cls_attr}><td>{index}</td><td>{elapsed:.3f}</td>"
            f"<td>{label}</td><td>{over_text}</td></tr>"
        )
    details = " · ".join(f"#{index} {escape(reason)}" for index, reason in failed.items())
    good = sample["outcomes"].get("ok", 0)
    count = f"{good}/{sample['samples']} successful" if cells else "Sampling skipped"
    errors = f" · {sample['error_pct']:g}% errors" if cells else ""
    if not rows:
        timings = (
            '<details class="timings"><summary>Request timings (skipped)</summary>'
            '<p class="timing-note">Work requests were skipped; no request timings were recorded.</p>'
            "</details>"
        )
    else:
        if limit is None:
            gate_note = "Overall p95 gate: no limit configured."
        elif sample.get("latency_exceeded"):
            gate_note = (
                f"Overall p95 gate: exceeded ({latency(sample)}). "
                "An individual slow request is distinct from failing the overall p95 gate."
            )
        elif sample.get("p95_ms") is None:
            gate_note = "Overall p95 gate: skipped."
        else:
            gate_note = (
                f"Overall p95 gate: within limit ({latency(sample)}). "
                "An individual slow request does not fail the overall p95 gate on its own."
            )
        noun = "request" if len(rows) == 1 else "requests"
        timings = (
            f'<details class="timings"><summary>Request timings ({len(rows)} {noun})</summary>'
            f'<p class="timing-note">{escape(gate_note)}</p>'
            '<div class="table-wrap"><table><thead><tr>'
            '<th scope="col">Request</th><th scope="col">Elapsed (ms)</th>'
            '<th scope="col">Outcome</th><th scope="col">Over p95 limit?</th>'
            f'</tr></thead><tbody>{"".join(rows)}</tbody></table></div></details>'
        )
    warm = f"Warm-up <b>{warm_up_summary(sample)}</b><br>" if "warm_up" in sample else ""
    return (f'<section><h2>{name} <strong>{percent(sample)}</strong></h2>'
            f'<p>Readiness <b>{escape(sample["ready"])}</b> · {count}{errors}<br>{warm}'
            f'Work p95 <b>{latency(sample)}</b></p>'
            f'<ol>{"".join(cells)}</ol>{timings}<div class="errors">{details}</div></section>')


def _render_html_shell(decision: str, label: str, summary: str, cards: str, footer: str) -> str:
    color = "#ffad92" if "BLOCK" in decision else "#70ecc2"
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>HTTP Release Gate · {decision}</title>
<style>
*{{box-sizing:border-box}}body{{background:#0c1621;color:#f0f5fa;margin:0;font:16px/1.55 system-ui,sans-serif}}
main{{max-width:860px;margin:4vw auto;padding:20px}}header,footer{{color:#a4b9ce;font:14px/1.6 monospace}}
header{{letter-spacing:1px;text-transform:uppercase}}h1{{margin:24px 0 0;color:{color};font-size:42px}}
p{{margin:4px 0 16px;color:#c9d8e8}}section{{margin:20px 0;border:1px solid #32485c;
padding:20px;border-radius:14px;background:#142333;break-inside:avoid}}
h2{{display:flex;justify-content:space-between;margin:0;font-size:22px}}strong{{font-variant-numeric:tabular-nums}}
ol{{display:grid;grid-template-columns:repeat(10,1fr);gap:6px;list-style:none;padding:0;margin:0}}
li{{background:#174a46;color:#99f3de;font:600 14px/2.6 monospace;text-align:center;border-radius:5px}}
.slow{{box-shadow:inset 0 -4px #ffce70;background:#524328;color:#ffe2aa}}
.bad{{background:#75332e;color:#ffe1d7;text-decoration:underline}}.errors{{color:#ffb49d;font:15px/1.6 monospace}}
.timings{{margin-top:14px;border-top:1px solid #32485c;padding-top:10px}}
.timings summary{{cursor:pointer;color:#c9d8e8;font:600 14px/1.5 monospace;border-radius:4px;padding:2px 4px}}
.timings summary:focus-visible{{outline:2px solid #70ecc2;outline-offset:2px}}
.timing-note{{margin:8px 0 10px;font-size:13px;color:#a4b9ce}}
.table-wrap{{overflow-x:auto}}
table{{width:100%;border-collapse:collapse;font:13px/1.5 monospace;font-variant-numeric:tabular-nums}}
th,td{{padding:6px 8px;border-bottom:1px solid #263a4d;text-align:left}}
th{{color:#a4b9ce;font-weight:600}}.slow-row td{{color:#ffe2aa}}.bad-row td{{color:#ffb49d}}
.errors:not(:empty){{margin-top:12px}}@media(max-width:550px){{ol{{grid-template-columns:repeat(5,1fr)}}}}
</style><main><header>HTTP Release Gate &nbsp; / &nbsp; {label}</header>
<h1>{decision}</h1><p>{escape(summary)}</p>{cards}
<footer>{footer}</footer></main></html>
"""


def _markdown_cell(value: str) -> str:
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace("\r", " ").replace("\n", " ")


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |",
             "| " + " | ".join("---" for _ in headers) + " |"]
    for row in rows:
        lines.append("| " + " | ".join(_markdown_cell(cell) for cell in row) + " |")
    return "\n".join(lines)


def markdown_report(report: dict) -> str:
    """Render a GitHub-flavored Markdown summary for one check."""
    table = markdown_table(
        ["Decision", "Readiness", "Success", "p95", "Explanation"],
        [[decision_label(report), report["ready"], percent(report), latency(report),
          explain(report)]],
    )
    return f"{table}\n\nWarm-up: {warm_up_summary(report)}" if "warm_up" in report else table


def markdown_suite_report(suite: dict) -> str:
    """Render a GitHub-flavored Markdown summary for a YAML policy run."""
    rows = []
    for index, report in enumerate(suite["endpoints"], 1):
        rows.append([report.get("name") or f"Endpoint {index}", decision_label(report),
                     report["ready"], percent(report), latency(report), explain(report)])
    table = markdown_table(["Endpoint", "Decision", "Readiness", "Success", "p95", "Explanation"], rows)
    ready = f"{suite['readiness']['explanation']}\n\n" if "readiness" in suite else ""
    return f"**Overall decision: {decision_label(suite)}**\n\n{ready}{table}"


def html_report(report: dict) -> str:
    decision = decision_label(report)
    label = "Synthetic demo" if "demo" in report else "Local HTTP check"
    cards = card("Baseline", report["baseline"]) if "baseline" in report else ""
    cards += card("Candidate", report)
    footer = (f"Minimum success {report['minimum_pct']}% · Each tile represents one request in submission order. "
              "Underlined numbers mark failures. Gold bars mark individual requests over the p95 limit. "
              "No deployment changes were made.")
    return _render_html_shell(decision, label, explain(report), cards, footer)


def html_suite_report(suite: dict) -> str:
    """Render a standalone HTML report for a multi-endpoint YAML policy run."""
    upper = decision_label(suite)
    reports = suite["endpoints"]
    cards = "".join(
        card(escape(r.get("name") or f"Endpoint {i}"), r)
        + (f"<p>{escape(r['explanation'])}</p>" if r["decision"] == "block" else "")
        for i, r in enumerate(reports, 1)
    )
    summary = f"Checked {len(reports)} endpoint(s). Overall decision: {upper}."
    if "readiness" in suite:
        ready = suite["readiness"]["explanation"]
        summary = f"{ready} {summary}" if suite["readiness"]["outcome"] == "ok" else f"{ready} Overall decision: {upper}."
    footer = ("Each tile represents one request in submission order. Underlined numbers mark failures. "
              "Gold bars mark individual requests over the p95 limit. No deployment changes were made.")
    return _render_html_shell(upper, "YAML policy suite", summary, cards, footer)
