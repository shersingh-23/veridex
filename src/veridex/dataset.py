"""Load JSONL files and report ALL problems in one pass."""

import json
from dataclasses import dataclass
from pathlib import Path

from .schema import RowError


@dataclass(frozen=True)
class DataError:
    file: str
    line: int
    field: str
    reason: str

    def __str__(self):
        where = f"{self.file}:{self.line}" if self.line else self.file
        field = f" [{self.field}]" if self.field else ""
        return f"{where}{field} {self.reason}"


class DatasetError(Exception):
    """Raised with the full list of problems found in a dataset."""

    def __init__(self, errors):
        self.errors = list(errors)
        head = "; ".join(str(e) for e in self.errors[:3])
        more = f" (+{len(self.errors) - 3} more)" if len(self.errors) > 3 else ""
        super().__init__(f"{len(self.errors)} problem(s): {head}{more}")


def load_jsonl(path, row_cls):
    """Return a list of row_cls objects, or raise DatasetError listing every bad row."""
    p = Path(path)
    name = str(path)
    errors = []
    rows = []
    seen = {}
    try:
        text = p.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        raise DatasetError([DataError(name, 0, "", "file not found")]) from None
    except UnicodeDecodeError as e:
        raise DatasetError([DataError(name, 0, "", f"not valid UTF-8: {e.reason}")]) from None
    for lineno, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            continue
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError as e:
            errors.append(DataError(name, lineno, "", f"malformed JSON: {e.msg}"))
            continue
        if not isinstance(obj, dict):
            errors.append(DataError(name, lineno, "", "line must be a JSON object"))
            continue
        try:
            row = row_cls.from_dict(obj)
        except RowError as e:
            errors.append(DataError(name, lineno, e.field, e.reason))
            continue
        key = _row_key(row)
        if key in seen:
            errors.append(DataError(name, lineno, "id", f"duplicate (first seen on line {seen[key]})"))
            continue
        seen[key] = lineno
        rows.append(row)
    if not rows and not errors:
        errors.append(DataError(name, 0, "", "file contains no rows"))
    if errors:
        raise DatasetError(errors)
    return rows


def _row_key(row):
    # Calibration rows may reuse an id across criteria; golden/output ids are unique.
    crit = getattr(row, "criterion", None)
    return (row.id, crit) if crit is not None else row.id


def join_outputs(golden, outputs):
    """Pair each golden row with its output. Report every missing or extra id."""
    out_by_id = {o.id: o for o in outputs}
    gold_ids = {g.id for g in golden}
    errors = []
    for g in golden:
        if g.id not in out_by_id:
            errors.append(DataError("outputs", 0, "id", f"missing output for golden id {g.id!r}"))
    for oid in out_by_id:
        if oid not in gold_ids:
            errors.append(DataError("outputs", 0, "id", f"output id {oid!r} not in golden set"))
    if errors:
        raise DatasetError(errors)
    return [(g, out_by_id[g.id]) for g in golden]
