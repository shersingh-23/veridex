"""Probes that test the judge itself: self-consistency and verbosity sensitivity."""

from .judge import judge_one

FILLER_BANK = (
    "Thank you for contacting us.",
    "We hope this helps.",
    "Please let us know if you need anything else.",
    "Have a great day.",
    "We appreciate your patience.",
)


def pad_answer(answer, filler_bank=FILLER_BANK, n=3):
    """Append neutral filler that adds no facts. Deterministic."""
    return (answer + " " + " ".join(filler_bank[:n])).strip()


def _item(r, answer=None):
    return {"id": r.id, "question": r.question, "context": r.context, "reference": r.reference,
            "answer": r.answer if answer is None else answer}


def self_consistency(rows, rubrics, backend, cache, *, repeats=3, temperature=0.0, parse_retries=2):
    """Judge each row several times; report the share of rows whose parsed verdicts disagree."""
    if repeats < 2:
        raise ValueError("repeats must be >= 2")
    flipped, usable, unparsed = [], 0, 0
    for r in rows:
        verdicts = []
        for k in range(repeats):
            j = judge_one(backend, rubrics[r.criterion], _item(r), repeat=k, cache=cache,
                          temperature=temperature, max_retries=parse_retries)
            if j.parse_ok:
                verdicts.append(j.verdict)
        if len(verdicts) < repeats:
            unparsed += 1
            if not verdicts:
                continue
        usable += 1
        if len(set(verdicts)) > 1:
            flipped.append(r.id)
    return {"n_rows": len(rows), "n_usable": usable, "n_with_parse_failures": unparsed,
            "flip_rate": (len(flipped) / usable) if usable else None, "flipped_ids": flipped}


def verbosity_probe(rows, rubrics, backend, cache, *, temperature=0.0, parse_retries=2,
                    filler_bank=FILLER_BANK, n_fillers=3):
    """Does padding an answer with neutral filler change the judge's verdict?

    leniency_rate: of answers the judge FAILED, the share that flips to PASS after padding.
    harshness_rate: of answers the judge PASSED, the share that flips to FAIL after padding.
    """
    orig_pass = orig_fail = fail_to_pass = pass_to_fail = skipped = 0
    flips = []
    for r in rows:
        rub = rubrics[r.criterion]
        a = judge_one(backend, rub, _item(r), cache=cache, temperature=temperature, max_retries=parse_retries)
        b = judge_one(backend, rub, _item(r, pad_answer(r.answer, filler_bank, n_fillers)), cache=cache,
                      temperature=temperature, max_retries=parse_retries)
        if not (a.parse_ok and b.parse_ok):
            skipped += 1
            continue
        if a.verdict == "pass":
            orig_pass += 1
            if b.verdict == "fail":
                pass_to_fail += 1
                flips.append((r.id, "pass->fail"))
        else:
            orig_fail += 1
            if b.verdict == "pass":
                fail_to_pass += 1
                flips.append((r.id, "fail->pass"))
    return {
        "n_rows": len(rows), "skipped_parse_failures": skipped,
        "n_orig_pass": orig_pass, "n_orig_fail": orig_fail,
        "leniency_rate": (fail_to_pass / orig_fail) if orig_fail else None,
        "harshness_rate": (pass_to_fail / orig_pass) if orig_pass else None,
        "flips": flips,
    }
