"""Markdown and static-HTML rendering. Pure functions: data in, text out."""

import html


def f(x, d=2):
    return "-" if x is None else f"{x:.{d}f}"


def ci(pair, d=2):
    if not pair or pair[0] is None:
        return "-"
    return f"[{pair[0]:.{d}f}, {pair[1]:.{d}f}]"


def fc(x, pair, d=2):
    """Value with its interval; a single dash when there is no value."""
    return "-" if x is None else f"{f(x, d)} {ci(pair, d)}"


def pct(x):
    return "-" if x is None else f"{100 * x:.0f}%"


def _table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |")
    return "\n".join(out)


def render_run(run):
    s, m = run["summary"], run["meta"]
    lines = [
        "# Veridex run report", "",
        f"- Judge: `{m['backend']}` / `{m['judge_model']}`  |  rubrics: {m['rubric_versions']}",
        f"- Rows: {s['n']}  |  mean score: **{f(s['mean_score'])}**  |  pass rate: **{pct(s['pass_rate'])}**",
        (f"- Rows failing deterministic checks: {s['checks_failed_rows']}  |  critical failures: "
         f"{s['critical_failures']}  |  judge parse failures: {s['parse_failures']}"),
        f"- Dataset sha256: `{(m.get('dataset_sha256') or '-')[:12]}`  |  commit: `{m.get('git_commit') or '-'}`", "",
        "## By criterion", "",
        _table(["criterion", "n", "pass rate", "parse failures"],
               [[k, v["n"], pct(v["pass"] / v["n"]) if v["n"] else "-", v["parse_failures"]]
                for k, v in sorted(s["by_criterion"].items())]), "",
        "## By tag (slice)", "",
        _table(["tag", "n", "mean score", "pass rate"],
               [[k, v["n"], f(v["mean_score"]), pct(v["pass_rate"])] for k, v in sorted(s["by_tag"].items())]), "",
        "## Lowest-scoring rows", "",
    ]
    worst = sorted(run["rows"], key=lambda r: r["score"])[:10]
    worst = [r for r in worst if not r["row_pass"]]
    if worst:
        lines.append(_table(["id", "score", "failed checks", "failed rubrics"],
                            [[r["id"], f(r["score"]),
                              ", ".join(c["name"] for c in r["checks"] if not c["passed"]) or "-",
                              ", ".join(j["criterion"] for j in r["judgements"] if j["verdict"] != "pass") or "-"]
                             for r in worst]))
    else:
        lines.append("All rows passed.")
    return "\n".join(lines) + "\n"


def render_calibration(rep, *, title="Judge calibration report", judge_label=""):
    lines = [f"# {title}", ""]
    if judge_label:
        lines += [f"Judge: `{judge_label}`", ""]
    lines += [f"Items: {rep['n_items']}  |  overall gate: **{'PASS' if rep['overall_gate_pass'] else 'FAIL'}**", "",
              "## Per criterion", "",
              _table(["criterion", "n", "agreement [95% Wilson]", "kappa [95% bootstrap]", "parse fail", "gate"],
                     [[k, c["n_parsed"], fc(c['agreement'], c['agreement_ci']),
                       fc(c['kappa'], c['kappa_ci']), pct(c["parse_failure_rate"]),
                       "pass" if c["gate_pass"] else "FAIL: " + "; ".join(c["gate_reasons"])]
                      for k, c in sorted(rep["criteria"].items())]), "",
              "## Confusion matrices (rows = human, columns = judge)", ""]
    for k, c in sorted(rep["criteria"].items()):
        cm = c["confusion"]
        if cm:
            lines.append(f"**{k}**: human pass -> judge pass {cm['pass']['pass']}, judge fail {cm['pass']['fail']}; "
                         f"human fail -> judge pass {cm['fail']['pass']}, judge fail {cm['fail']['fail']}")
            lines.append("")
    lines += ["## Slices (pooled across criteria)", "",
              _table(["slice", "n", "agreement", "kappa", "status"],
                     [[k, v["n_parsed"], f(v["agreement"]), f(v["kappa"]), v["status"]]
                      for k, v in sorted(rep["slices"].items())]), "",
              "'unproven' means too few items to say anything about this slice.", "",
              "## Disagreements (judge differs from human)", ""]
    if rep["disagreements"]:
        lines.append(_table(["id", "criterion", "human", "judge", "human note", "judge reasoning"],
                            [[d["id"], d["criterion"], d["human"], d["judge"] or "unparsed",
                              d["note"] or "-", (d["reasoning"] or "-")[:120]] for d in rep["disagreements"]]))
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def render_diff(d, *, base_label="base", head_label="head"):
    lines = [
        "# Veridex regression report", "",
        f"**Severity: {d['severity'].upper()}**  (exit code {d['exit_code']})", "",
        f"- Rows compared: {d['n']}  |  max allowed drop: {d['max_drop']}",
        f"- Mean score {base_label}: {f(d['mean_base'], 3)}  ->  {head_label}: {f(d['mean_head'], 3)}",
        f"- Mean change: **{f(d['mean_delta'], 3)}**, 95% paired-bootstrap interval {ci(d['ci'], 3)}",
        f"- Pass rate: {pct(d['pass_rate_base'])} -> {pct(d['pass_rate_head'])}", ""]
    if d["notes"]:
        lines += ["## Notes", ""] + [f"- {n}" for n in d["notes"]] + [""]
    lines += ["## Change by tag", "",
              _table(["tag", "n", "mean change"], [[k, v["n"], f(v["mean_delta"], 3)]
                                                   for k, v in sorted(d["by_tag"].items())]), "",
              "## Worst regressions", ""]
    lines.append(_table(["id", "base", "head", "change"], [[r["id"], f(r["base"]), f(r["head"]), f(r["delta"])]
                                                           for r in d["worst"]]) if d["worst"] else "None.")
    return "\n".join(lines) + "\n"


def render_probe(kind, r):
    if kind == "verbosity":
        return ("# Verbosity probe\n\n"
                f"- Rows: {r['n_rows']} (skipped for parse failures: {r['skipped_parse_failures']})\n"
                f"- Originally failed: {r['n_orig_fail']}  |  leniency rate (fail -> pass after padding): "
                f"**{pct(r['leniency_rate'])}**\n"
                f"- Originally passed: {r['n_orig_pass']}  |  harshness rate (pass -> fail after padding): "
                f"**{pct(r['harshness_rate'])}**\n"
                f"- Flipped rows: {r['flips'] or 'none'}\n")
    return ("# Self-consistency probe\n\n"
            f"- Rows: {r['n_rows']}  |  usable: {r['n_usable']}  |  with parse failures: {r['n_with_parse_failures']}\n"
            f"- Flip rate: **{pct(r['flip_rate'])}**\n- Flipped ids: {r['flipped_ids'] or 'none'}\n")


def leaderboard_rows(entries):
    """entries: list of dicts {label, model, report}. Sorted by kappa CI lower bound (undefined last)."""
    out = []
    for e in entries:
        p = e["report"]["pooled"]
        lo = p["kappa_ci"][0] if p["kappa_ci"] else None
        out.append({**e, "pooled": p, "kappa_lower": lo})
    out.sort(key=lambda x: (x["kappa_lower"] is None, -(x["kappa_lower"] or 0)))
    return out


def render_leaderboard(entries, *, title="Judge leaderboard"):
    rows = leaderboard_rows(entries)
    body = _table(["rank", "judge", "n", "kappa [95%]", "agreement [Wilson]", "parse fail", "gate"],
                  [[i + 1, f"{r['label']} ({r['model']})", r["pooled"]["n_parsed"],
                    fc(r['pooled']['kappa'], r['pooled']['kappa_ci']),
                    fc(r['pooled']['agreement'], r['pooled']['agreement_ci']),
                    pct(r["pooled"]["parse_failure_rate"]),
                    "pass" if r["report"]["overall_gate_pass"] else "fail"] for i, r in enumerate(rows)])
    return (f"# {title}\n\nRanked by the LOWER bound of the kappa interval, so small-sample luck does not win. "
            "Pooled across criteria.\n\n" + body + "\n")


_CSS = """:root{--bg:#fff;--fg:#1a1a1a;--mut:#666;--line:#ddd;--ok:#1a7f37;--bad:#b3261e}
@media(prefers-color-scheme:dark){:root{--bg:#161616;--fg:#eee;--mut:#aaa;--line:#333;--ok:#4cc26a;--bad:#ff8a80}}
body{background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,sans-serif;max-width:900px;margin:2rem auto;padding:0 1rem}
table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{border-bottom:1px solid var(--line);padding:.4rem .6rem;text-align:left}
.mut{color:var(--mut)}.ok{color:var(--ok);font-weight:600}.bad{color:var(--bad);font-weight:600}"""


def render_html_card(entries, *, title="Veridex report card", note=""):
    rows = leaderboard_rows(entries)
    e = html.escape
    trs = []
    for i, r in enumerate(rows):
        p = r["pooled"]
        cls = "ok" if r["report"]["overall_gate_pass"] else "bad"
        trs.append(f"<tr><td>{i + 1}</td><td>{e(r['label'])} <span class='mut'>{e(str(r['model']))}</span></td>"
                   f"<td>{p['n_parsed']}</td><td>{e(fc(p['kappa'], p['kappa_ci']))}</td>"
                   f"<td>{e(fc(p['agreement'], p['agreement_ci']))}</td><td>{e(pct(p['parse_failure_rate']))}</td>"
                   f"<td class='{cls}'>{'pass' if r['report']['overall_gate_pass'] else 'fail'}</td></tr>")
    return (f"<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"<meta name='viewport' content='width=device-width,initial-scale=1'><title>{e(title)}</title>"
            f"<style>{_CSS}</style></head><body><h1>{e(title)}</h1>"
            f"<p class='mut'>Ranked by the lower bound of the 95% kappa interval. Pooled across criteria. "
            f"{e(note)}</p><table><thead><tr><th>#</th><th>Judge</th><th>n</th><th>kappa [95%]</th>"
            f"<th>agreement [Wilson]</th><th>parse fail</th><th>gate</th></tr></thead><tbody>"
            + "".join(trs) + "</tbody></table></body></html>\n")


def render_agreement(res, *, label_a="labeler A", label_b="labeler B"):
    o = res["overall"]
    lines = [f"# Label agreement: {label_a} vs {label_b}", "",
             f"- Items compared: {o['n']}  (only in A: {res['only_in_a']}, only in B: {res['only_in_b']})",
             f"- Agreement: **{f(o['agreement'])}** {ci(o['agreement_ci'])}  |  kappa: **{f(o['kappa'])}** {ci(o['kappa_ci'])}",
             "- Rule of thumb for your own relabel (intra-rater): aim for kappa >= 0.7; lower means the rubric is ambiguous.", "",
             "## Per criterion", "",
             _table(["criterion", "n", "agreement", "kappa"],
                    [[k, v["n"], f(v["agreement"]), f(v["kappa"])] for k, v in sorted(res["criteria"].items())]), "",
             "## Disagreements", ""]
    if res["disagreements"]:
        lines.append(_table(["id", "criterion", label_a, label_b, "note A", "note B"],
                            [[d["id"], d["criterion"], d["a"], d["b"], d["note_a"] or "-", d["note_b"] or "-"]
                             for d in res["disagreements"]]))
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def _quote(text):
    lines = (text or "").splitlines() or [""]
    return "\n".join("> " + ln for ln in lines)


def render_gallery(items, *, top=10, title="Judge failure gallery"):
    """Shareable examples of where the judge disagreed with the human. Most dangerous first."""
    bad = [x for x in items if x["judge"] != x["human"]]

    def danger(x):
        if x["judge"] == "pass" and x["human"] == "fail":
            return 0  # false pass: the judge approved a wrong answer
        if x["judge"] is None:
            return 2  # unparsed
        return 1      # false fail: the judge rejected a good answer

    bad.sort(key=lambda x: (danger(x), x["id"]))
    names = {0: "FALSE PASS (judge approved an answer the human failed)",
             1: "FALSE FAIL (judge rejected an answer the human passed)", 2: "UNPARSED (no usable verdict)"}
    lines = [f"# {title}", "", f"{len(bad)} disagreement(s) out of {len(items)} items; showing {min(top, len(bad))}.", ""]
    if not bad:
        lines.append("The judge agreed with the human on every item.")
    for i, x in enumerate(bad[:top], 1):
        lines += [f"## {i}. {names[danger(x)]}", "",
                  f"- Item `{x['id']}` | criterion `{x['criterion']}` | tags {x['tags'] or '-'}",
                  f"- Human: **{x['human']}** ({x['note'] or 'no note'})",
                  f"- Judge: **{x['judge'] or 'unparsed'}**", "",
                  "Question:", _quote(x.get("question", "")), "", "Answer:", _quote(x.get("answer", "")), "",
                  "Judge reasoning:", _quote(x.get("reasoning", "") or "(none)"), ""]
    return "\n".join(lines) + "\n"
