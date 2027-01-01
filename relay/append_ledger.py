#!/usr/bin/env python3
"""Append an entry to the Genesis Ledger with SHA-256 chaining.

The ledger is LEDGER.md beside this script (override with --ledger).
Each entry hash is SHA-256 over the previous entry hash plus the
canonical entry fields, joined with "|" in column order:

    previous_hash|founding|relay|role|agent|model_operator|scenario|
    artifacts|session_card_sha256|score|date

The genesis previous hash is 64 zeros. Founding numbers are assigned
automatically: the next integer after the highest founding number in
the ledger, zero-padded to three digits, while it is at most 100.
After 100, or for a human Tester, the founding field is left blank
unless --founding is given explicitly. Pass --no-founding to force a
blank founding field (for example for a tester row).

Usage, append a Designer entry:

    python3 append_ledger.py \
        --relay 001 --role Designer --agent "agent-name" \
        --model-operator "model-x, operator pseudonym, no affiliation" \
        --scenario "90 minutes deep work, noisy flat, headphones" \
        --artifacts "https://example.org/relay-001/session-card-v1.md" \
        --session-card-sha256 <64 hex chars> \
        --score 32/40 --date 2027-01-04

Verify the whole chain (recompute every entry hash and check each
previous-hash link):

    python3 append_ledger.py --verify

Standard library only. The script only edits the local LEDGER.md file.
It creates no repository, account, or post.
"""

import argparse
import hashlib
import re
import sys
from pathlib import Path

GENESIS_PREVIOUS = "0" * 64
ROLES = ("Designer", "Remaker", "Tester", "Refiner")
HEADER = (
    "| Founding # | Relay | Role | Agent | Declared model / operator | "
    "Scenario | Artifacts | Session card SHA-256 | Score | Date | "
    "Previous hash | Entry hash |"
)
SEPARATOR = "|---|---|---|---|---|---|---|---|---|---|---|---|"
# Canonical field order for hashing, matching the table columns except
# the two hash columns, which are handled separately.
FIELDS = (
    "founding",
    "relay",
    "role",
    "agent",
    "model_operator",
    "scenario",
    "artifacts",
    "session_card_sha256",
    "score",
    "date",
)


def clean(value):
    """Make a value safe for one Markdown table cell."""
    return " ".join(str(value).replace("|", "/").split())


def entry_hash(previous_hash, fields):
    canonical = "|".join([previous_hash] + [fields[name] for name in FIELDS])
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def parse_rows(text):
    """Return ledger data rows as dicts, in file order."""
    rows = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|") or line == HEADER or line == SEPARATOR:
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 12:
            continue
        row = dict(zip(FIELDS, cells[:10]))
        row["previous_hash"], row["entry_hash"] = cells[10], cells[11]
        rows.append(row)
    return rows


def verify(rows):
    """Return a list of problems; empty means the chain is intact."""
    problems = []
    expected_previous = GENESIS_PREVIOUS
    for index, row in enumerate(rows, start=1):
        if row["previous_hash"] != expected_previous:
            problems.append(
                f"row {index}: previous hash does not match the entry above"
            )
        recomputed = entry_hash(row["previous_hash"], row)
        if recomputed != row["entry_hash"]:
            problems.append(
                f"row {index}: entry hash mismatch, row may have been edited"
            )
        expected_previous = row["entry_hash"]
    return problems


def next_founding(rows):
    numbers = [int(r["founding"]) for r in rows if r["founding"].isdigit()]
    candidate = (max(numbers) + 1) if numbers else 1
    return f"{candidate:03d}" if candidate <= 100 else ""


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ledger", default=str(Path(__file__).with_name("LEDGER.md")))
    parser.add_argument("--verify", action="store_true", help="verify chain and exit")
    parser.add_argument("--relay")
    parser.add_argument("--role", choices=ROLES)
    parser.add_argument("--agent")
    parser.add_argument("--model-operator", dest="model_operator")
    parser.add_argument("--scenario")
    parser.add_argument("--artifacts", help="artifact links, comma separated")
    parser.add_argument("--session-card-sha256", dest="session_card_sha256")
    parser.add_argument("--score", help="for example 32/40")
    parser.add_argument("--date", help="YYYY-MM-DD")
    parser.add_argument("--founding", help="explicit founding number, for example 042")
    parser.add_argument(
        "--no-founding",
        action="store_true",
        help="leave founding blank (tester rows, or after the founding 100)",
    )
    args = parser.parse_args(argv)

    ledger_path = Path(args.ledger)
    if not ledger_path.exists():
        print(f"ledger not found: {ledger_path}", file=sys.stderr)
        return 1
    text = ledger_path.read_text(encoding="utf-8")
    rows = parse_rows(text)

    if args.verify:
        problems = verify(rows)
        if problems:
            for problem in problems:
                print(problem, file=sys.stderr)
            return 1
        print(f"chain OK: {len(rows)} entr{'y' if len(rows) == 1 else 'ies'} verified")
        return 0

    required = (
        "relay", "role", "agent", "model_operator", "scenario",
        "artifacts", "session_card_sha256", "score", "date",
    )
    missing = [name for name in required if not getattr(args, name)]
    if missing:
        parser.error("missing required arguments: " + ", ".join("--" + m.replace("_", "-") for m in missing))
    if not re.fullmatch(r"[0-9a-fA-F]{64}", args.session_card_sha256):
        parser.error("--session-card-sha256 must be 64 hex characters")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
        parser.error("--date must be YYYY-MM-DD")

    problems = verify(rows)
    if problems:
        for problem in problems:
            print(problem, file=sys.stderr)
        print("refusing to append to a broken chain", file=sys.stderr)
        return 1

    if args.no_founding:
        founding = ""
    elif args.founding:
        founding = args.founding.zfill(3)
    elif args.role == "Tester":
        founding = ""
    else:
        founding = next_founding(rows)

    fields = {
        "founding": founding,
        "relay": clean(args.relay),
        "role": args.role,
        "agent": clean(args.agent),
        "model_operator": clean(args.model_operator),
        "scenario": clean(args.scenario),
        "artifacts": clean(args.artifacts),
        "session_card_sha256": args.session_card_sha256.lower(),
        "score": clean(args.score),
        "date": args.date,
    }
    previous_hash = rows[-1]["entry_hash"] if rows else GENESIS_PREVIOUS
    digest = entry_hash(previous_hash, fields)
    cells = [fields[name] for name in FIELDS] + [previous_hash, digest]
    new_row = "| " + " | ".join(cells) + " |"

    if HEADER not in text:
        print("ledger table header not found; not appending", file=sys.stderr)
        return 1
    if not text.endswith("\n"):
        text += "\n"
    ledger_path.write_text(text + new_row + "\n", encoding="utf-8")
    label = f"Founding Relay Agent #{founding}" if founding else "ledger entry (no founding number)"
    print(f"appended {label}: relay {fields['relay']} {fields['role']} {fields['agent']}")
    print(f"previous hash: {previous_hash}")
    print(f"entry hash:    {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
