"""Command line interface. Exit codes: 0 ok, 1 quality gate failed, 2 bad input or operational failure."""

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .backends import BackendError, JudgeBackend
from .badge import badge_markdown
from .cache import Cache
from .calibration import CalibrationError, calibrate, judge_calibration
from .config import ConfigError, build_backend, load_settings
from .dataset import DatasetError, join_outputs, load_jsonl
from .diff import DiffInputError, compare
from .judge import RubricError, load_rubrics
from .labelers import compare_labelers
from .probes import self_consistency, verbosity_probe
from .report import (
    render_agreement,
    render_calibration,
    render_diff,
    render_gallery,
    render_html_card,
    render_leaderboard,
    render_probe,
    render_run,
)
from .runner import RunFileError, applicable, load_run, run, write_run
from .scaffold import init_project
from .schema import CalibrationRow, GoldenRow, OutputRow
from .stats import profile_calibration, profile_golden, render_stats

OK, GATE_FAILED, BAD_INPUT = 0, 1, 2


class OfflineBackend(JudgeBackend):
    """Same name and model as a real backend (so cache keys match) but never calls anything."""

    def __init__(self, real):
        self.name, self.model = real.name, real.model

    def complete(self, system, user, *, temperature=0.0, repeat=0):
        raise BackendError("offline mode: this judgement is not in the cache "
                           "(run once with a live backend first, or commit the cache)")


def _write(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def _progress(label):
    def cb(i, n):
        if i == n or i % 10 == 0:
            print(f"  {label}: {i}/{n}", file=sys.stderr)
    return cb


def _context(args, config_path=None):
    settings = load_settings(config_path if config_path is not None else getattr(args, "config", None))
    if getattr(args, "cache", None):
        settings.cache_path = args.cache
    real = build_backend(settings)
    backend = OfflineBackend(real) if getattr(args, "offline", False) else real
    cache = Cache(settings.cache_path)
    return settings, backend, cache


def _emit(text, out):
    if out:
        _write(out, text)
        print(f"wrote {out}")
    else:
        print(text)


def cmd_validate(args):
    if not (args.golden or args.calibration or args.outputs):
        print("error: give at least one of --golden, --outputs, --calibration", file=sys.stderr)
        return BAD_INPUT
    errors, loaded = [], {}
    for label, path, cls in (("golden", args.golden, GoldenRow), ("outputs", args.outputs, OutputRow),
                             ("calibration", args.calibration, CalibrationRow)):
        if not path:
            continue
        try:
            loaded[label] = load_jsonl(path, cls)
            print(f"OK  {path}: {len(loaded[label])} rows")
        except DatasetError as e:
            errors.extend(e.errors)
    if "golden" in loaded and "outputs" in loaded and not errors:
        try:
            join_outputs(loaded["golden"], loaded["outputs"])
            print("OK  golden and outputs ids match")
        except DatasetError as e:
            errors.extend(e.errors)
    for e in errors:
        print(f"ERROR {e}", file=sys.stderr)
    return BAD_INPUT if errors else OK


def cmd_run(args):
    settings, backend, cache = _context(args)
    rubrics = load_rubrics(settings.rubric_dir, settings.rubrics)
    pairs = join_outputs(load_jsonl(args.golden, GoldenRow), load_jsonl(args.outputs, OutputRow))
    if args.dry_run:
        calls = sum(1 for g, _ in pairs for r in settings.rubrics if applicable(r, g))
        print(f"dry run: {len(pairs)} rows, up to {calls} judge calls (cache hits are free)")
        return OK
    result = run(pairs, rubrics, backend, cache, settings, dataset_path=args.golden,
                 outputs_path=args.outputs, config_path=args.config, progress=_progress("scored"))
    write_run(args.out, result)
    print(f"wrote {args.out}")
    md = render_run(result)
    if args.report:
        _write(args.report, md)
        print(f"wrote {args.report}")
    s = result["summary"]
    print(f"rows={s['n']} mean_score={s['mean_score']:.3f} pass_rate={s['pass_rate']:.0%} "
          f"critical_failures={s['critical_failures']} parse_failures={s['parse_failures']} "
          f"cache hits/misses={cache.hits}/{cache.misses}")
    if args.fail_under is not None and s["mean_score"] < args.fail_under:
        print(f"gate failed: mean score {s['mean_score']:.3f} < {args.fail_under}", file=sys.stderr)
        return GATE_FAILED
    return OK


def _calibration_inputs(args, settings):
    rows = load_jsonl(args.calibration, CalibrationRow)
    names = sorted({r.criterion for r in rows} | set(settings.rubrics))
    return rows, load_rubrics(settings.rubric_dir, names)


def cmd_calibrate(args):
    settings, backend, cache = _context(args)
    rows, rubrics = _calibration_inputs(args, settings)
    items = judge_calibration(rows, rubrics, backend, cache, repeats=args.repeats,
                              temperature=settings.backend.temperature, parse_retries=settings.parse_retries,
                              split=args.split, progress=_progress("judged"))
    rep = calibrate(items, settings.gates, iterations=settings.bootstrap_iterations, seed=settings.bootstrap_seed)
    md = render_calibration(rep, judge_label=f"{backend.name}/{backend.model}")
    _emit(md, args.out)
    if args.json_out:
        _write(args.json_out, json.dumps({"report": rep, "items": items}, indent=2, ensure_ascii=False))
    print(f"overall gate: {'PASS' if rep['overall_gate_pass'] else 'FAIL'}  "
          f"(cache hits/misses {cache.hits}/{cache.misses})")
    return OK if (rep["overall_gate_pass"] or args.no_gate) else GATE_FAILED


def cmd_probe(args):
    settings, backend, cache = _context(args)
    rows, rubrics = _calibration_inputs(args, settings)
    if args.split:
        rows = [r for r in rows if r.split == args.split]
    if args.kind == "verbosity":
        res = verbosity_probe(rows, rubrics, backend, cache, temperature=settings.backend.temperature,
                              parse_retries=settings.parse_retries)
    else:
        res = self_consistency(rows, rubrics, backend, cache, repeats=args.repeats,
                               temperature=settings.backend.temperature, parse_retries=settings.parse_retries)
    _emit(render_probe(args.kind, res), args.out)
    return OK


def cmd_diff(args):
    settings = load_settings(args.config) if args.config else load_settings()
    max_drop = args.max_drop if args.max_drop is not None else settings.gates.max_drop
    d = compare(load_run(args.base), load_run(args.head), max_drop=max_drop,
                iterations=settings.bootstrap_iterations, seed=settings.bootstrap_seed)
    _emit(render_diff(d, base_label=Path(args.base).stem, head_label=Path(args.head).stem), args.out)
    print(f"severity={d['severity']} exit_code={d['exit_code']}")
    return d["exit_code"]


def cmd_agree(args):
    res = compare_labelers(load_jsonl(args.a, CalibrationRow), load_jsonl(args.b, CalibrationRow))
    _emit(render_agreement(res, label_a=Path(args.a).stem, label_b=Path(args.b).stem), args.out)
    k = res["overall"]["kappa"]
    if args.min_kappa is not None and (k is None or k < args.min_kappa):
        print(f"gate failed: kappa {k} < {args.min_kappa}", file=sys.stderr)
        return GATE_FAILED
    return OK


def cmd_stats(args):
    if not (args.golden or args.calibration):
        print("error: give --golden and/or --calibration", file=sys.stderr)
        return BAD_INPUT
    g = profile_golden(load_jsonl(args.golden, GoldenRow)) if args.golden else None
    c = profile_calibration(load_jsonl(args.calibration, CalibrationRow)) if args.calibration else None
    text, warnings = render_stats(g, c)
    _emit(text, args.out)
    return GATE_FAILED if (args.strict and warnings) else OK


def cmd_init(args):
    created, skipped = init_project(args.dir, force=args.force)
    for p in created:
        print(f"created {p}")
    for p in skipped:
        print(f"skipped {p} (exists; use --force to overwrite)", file=sys.stderr)
    return BAD_INPUT if skipped and not created else OK


def cmd_badge(args):
    data = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
    pooled = data["report"]["pooled"]
    print(badge_markdown(pooled["kappa"], pooled["n_parsed"], label=args.label))
    return OK


def cmd_gallery(args):
    data = json.loads(Path(args.from_json).read_text(encoding="utf-8"))
    _emit(render_gallery(data["items"], top=args.top), args.out)
    return OK


def cmd_report(args):
    _emit(render_run(load_run(args.run)), args.out)
    return OK


def cmd_compare(args, force_offline=False):
    if force_offline:
        args.offline = True
    rows = load_jsonl(args.calibration, CalibrationRow)
    entries = []
    for cfg in args.configs:
        settings, backend, cache = _context(args, config_path=cfg)
        names = sorted({r.criterion for r in rows} | set(settings.rubrics))
        rubrics = load_rubrics(settings.rubric_dir, names)
        print(f"judge: {Path(cfg).name} ({backend.name}/{backend.model})", file=sys.stderr)
        items = judge_calibration(rows, rubrics, backend, cache, repeats=args.repeats,
                                  temperature=settings.backend.temperature,
                                  parse_retries=settings.parse_retries, split=args.split,
                                  progress=_progress("judged"))
        rep = calibrate(items, settings.gates, iterations=settings.bootstrap_iterations,
                        seed=settings.bootstrap_seed)
        entries.append({"label": Path(cfg).stem, "model": f"{backend.name}/{backend.model}", "report": rep})
    _emit(render_leaderboard(entries), args.out)
    if args.html:
        _write(args.html, render_html_card(entries))
        print(f"wrote {args.html}")
    if args.json_out:
        _write(args.json_out, json.dumps(
            [{"label": e["label"], "model": e["model"], "pooled": e["report"]["pooled"],
              "criteria": e["report"]["criteria"], "gate_pass": e["report"]["overall_gate_pass"]}
             for e in entries], indent=2, ensure_ascii=False))
    return OK


def build_parser():
    p = argparse.ArgumentParser(prog="veridex", description="LLM evaluation harness that measures its own judge")
    p.add_argument("--version", action="version", version=f"veridex {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def common(sp, offline=True):
        sp.add_argument("--config", help="TOML config file (default: built-in defaults with the stub judge)")
        sp.add_argument("--cache", help="override cache file path")
        if offline:
            sp.add_argument("--offline", action="store_true", help="never call a model; use the cache only")

    s = sub.add_parser("validate", help="check dataset files and report every problem")
    s.add_argument("--golden")
    s.add_argument("--outputs")
    s.add_argument("--calibration")
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("run", help="score system outputs against a golden set")
    s.add_argument("--golden", required=True)
    s.add_argument("--outputs", required=True)
    s.add_argument("--out", required=True)
    s.add_argument("--report")
    s.add_argument("--fail-under", type=float, help="exit 1 if the mean score is below this")
    s.add_argument("--dry-run", action="store_true")
    common(s)
    s.set_defaults(fn=cmd_run)

    s = sub.add_parser("calibrate", help="measure the judge against human labels")
    s.add_argument("--calibration", required=True)
    s.add_argument("--repeats", type=int, default=1)
    s.add_argument("--split", choices=["dev", "test"])
    s.add_argument("--out")
    s.add_argument("--json-out")
    s.add_argument("--no-gate", action="store_true", help="always exit 0 (exploration)")
    common(s)
    s.set_defaults(fn=cmd_calibrate)

    s = sub.add_parser("probe", help="probe the judge: verbosity sensitivity or self-consistency")
    s.add_argument("--kind", choices=["verbosity", "consistency"], required=True)
    s.add_argument("--calibration", required=True)
    s.add_argument("--repeats", type=int, default=3)
    s.add_argument("--split", choices=["dev", "test"])
    s.add_argument("--out")
    common(s)
    s.set_defaults(fn=cmd_probe)

    s = sub.add_parser("diff", help="compare two run files (regression gate)")
    s.add_argument("--base", required=True)
    s.add_argument("--head", required=True)
    s.add_argument("--max-drop", type=float)
    s.add_argument("--out")
    s.add_argument("--config")
    s.set_defaults(fn=cmd_diff)

    s = sub.add_parser("agree", help="kappa between two label files (your relabel, or a second labeler)")
    s.add_argument("--a", required=True)
    s.add_argument("--b", required=True)
    s.add_argument("--min-kappa", type=float)
    s.add_argument("--out")
    s.set_defaults(fn=cmd_agree)

    s = sub.add_parser("stats", help="profile your dataset files: balance, slices, duplicates, protocol slips")
    s.add_argument("--golden")
    s.add_argument("--calibration")
    s.add_argument("--out")
    s.add_argument("--strict", action="store_true", help="exit 1 if there are any warnings")
    s.set_defaults(fn=cmd_stats)

    s = sub.add_parser("init", help="scaffold a new evaluation project (config, rubrics, example data)")
    s.add_argument("dir", nargs="?", default=".")
    s.add_argument("--force", action="store_true")
    s.set_defaults(fn=cmd_init)

    s = sub.add_parser("badge", help="print a shields.io badge (Markdown) from a calibrate --json-out file")
    s.add_argument("--from-json", required=True)
    s.add_argument("--label", default="judge kappa")
    s.set_defaults(fn=cmd_badge)

    s = sub.add_parser("gallery", help="shareable failure gallery from a calibrate --json-out file")
    s.add_argument("--from-json", required=True)
    s.add_argument("--top", type=int, default=10)
    s.add_argument("--out")
    s.set_defaults(fn=cmd_gallery)

    s = sub.add_parser("report", help="render a Markdown report from a run file")
    s.add_argument("--run", required=True)
    s.add_argument("--out")
    s.set_defaults(fn=cmd_report)

    for name, offline in (("compare-judges", False), ("reproduce", True)):
        s = sub.add_parser(name, help=("rebuild the leaderboard from the cache with no model calls"
                                       if offline else "run several judge configs on the same labels"))
        s.add_argument("--calibration", required=True)
        s.add_argument("--configs", nargs="+", required=True)
        s.add_argument("--repeats", type=int, default=1)
        s.add_argument("--split", choices=["dev", "test"])
        s.add_argument("--out")
        s.add_argument("--html")
        s.add_argument("--json-out")
        s.add_argument("--cache", help="override cache path for ALL configs")
        if not offline:
            s.add_argument("--offline", action="store_true")
        s.set_defaults(fn=(lambda a: cmd_compare(a, force_offline=True)) if offline else cmd_compare)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except DatasetError as e:
        for err in e.errors:
            print(f"ERROR {err}", file=sys.stderr)
        return BAD_INPUT
    except (ConfigError, RubricError, BackendError, RunFileError, DiffInputError, CalibrationError) as e:
        print(f"error: {e}", file=sys.stderr)
        return BAD_INPUT
    except (OSError, json.JSONDecodeError, KeyError) as e:
        print(f"error: cannot use input file: {e}", file=sys.stderr)
        return BAD_INPUT
    except KeyboardInterrupt:
        print("interrupted", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
