# Copyright (C) 2026 Junpin Moon
# SPDX-License-Identifier: GPL-2.0-or-later
"""UTF-8 CSV from raw values plus a sidecar for unambiguous typed round trips."""
import csv
import io
import json
import math
from pathlib import Path

from .spatial import clean


def encode(value, decimal):
    value = clean(value)
    if value is None:
        return "\\N", "null"
    if isinstance(value, bool):
        return ("1" if value else "0"), "bool"
    if isinstance(value, int):
        return str(value), "int"
    if isinstance(value, float):
        if not math.isfinite(value):
            return repr(value), "float"
        return repr(value).replace(".", decimal), "float"
    # Escape literal backslashes so a text value cannot impersonate NULL.
    return str(value).replace("\\", "\\\\"), "text"


def serialize(rows, decimal=".", delimiter=";"):
    if decimal not in (".", ",") or delimiter not in (";", ",", "\t"):
        raise ValueError("Unsupported decimal separator or delimiter")
    if decimal == delimiter:
        raise ValueError("Decimal separator and delimiter must differ")
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=delimiter, lineterminator="\n")
    types = []
    for row in rows:
        encoded = [encode(v, decimal) for v in row]
        writer.writerow([v for v, _ in encoded])
        types.append([t for _, t in encoded])
    return buffer.getvalue(), dict(format="overlay-pivot-csv-1", decimal=decimal,
                                  delimiter=delimiter, null="\\N", types=types)


def write_csv(path, rows, decimal=".", delimiter=";"):
    text, schema = serialize(rows, decimal, delimiter)
    path = Path(path)
    path.write_text(text, encoding="utf-8", newline="")
    Path(str(path)+".schema.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")


def read_csv(path):
    path = Path(path)
    schema = json.loads(Path(str(path)+".schema.json").read_text(encoding="utf-8"))
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.reader(stream, delimiter=schema["delimiter"]))
    if len(rows) != len(schema["types"]):
        raise ValueError("CSV/schema row count mismatch")
    result = []
    for row, types in zip(rows, schema["types"]):
        if len(row) != len(types):
            raise ValueError("CSV/schema column count mismatch")
        decoded = []
        for value, kind in zip(row, types):
            if kind == "null":
                if value != "\\N":
                    raise ValueError("Invalid NULL token")
                value = None
            elif kind == "float":
                value = float(value.replace(schema["decimal"], "."))
            elif kind == "int":
                value = int(value)
            elif kind == "bool":
                value = value == "1"
            else:
                value = value.replace("\\\\", "\\")
            decoded.append(value)
        result.append(decoded)
    return result
