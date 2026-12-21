"""Render GitHub tables from the verified static audit. No guest or log parsing."""
import json
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parent
SITE = ROOT / 'history'


def counts(row):
    return ' · '.join(f'{s} {row.get(s, 0)}' for s in ('PASS', 'FAIL', 'SKIP', 'TIMEOUT', 'XFAIL'))


def render():
    o = json.loads((SITE / 'overview.json').read_bytes())
    a, b = o['baseline'], o['latest_comparable']
    states = [json.loads((SITE / 'runs' / x / 'results.json').read_bytes())['cases']
              for x in (a, b)]
    head = [f'# {b} · {o["platform"]}', '',
            f'Baseline {a} · latest comparable {b} · latest attempt {o["latest_attempt"]}', '',
            f'Fixed denominator: {o["denominator"]} registered entries. '
            f'PASS change: {o["delta_pp"]:+} percentage points.', '',
            '![Full runs](trend.svg)', '']
    for rid in (a, b):
        head.extend([f'[{rid}](runs/{rid}/recipe.json) · {counts(o["runs"][rid]["counts"])}', ''])
    head.extend(['[Audit and limitations](README.md) · [Source](overview.json)', '',
                 '| # | Collection | Current entry verdicts | Details |', '|---:|---|---|---|'])
    entries = [f'# Registered entries · {a} → {b}', '',
               'Line numbers refer to each decompressed `serial.txt.gz`. '
               'Use the static site for subtests, reasons and other attempts.', '']
    for n, (name, row) in enumerate(sorted(o['collections'].items()), 1):
        assert row['run_id'] == b
        head.append(f'| {n} | `{name}` | {counts(row["counts"])} | [Open](ENTRIES.md#c{n}) |')
        entries.extend([f'## c{n}', '', f'**{name}** · [All collections](SUMMARY.md)', '',
                        f'| Entry | {a} | {b} | {a} lines | {b} lines |', '|---|---|---|---|---|'])
        for key in row['ids']:
            before, after = (s[key] for s in states)
            spans = [f'{e["start"]}–{e["end"]}' if e else '—'
                     for e in (before['evidence'], after['evidence'])]
            entries.append(f'| `{key}` | {before["status"]} | {after["status"]} | {spans[0]} | {spans[1]} |')
        entries.append('')
    for file, lines in [('SUMMARY.md', head), ('ENTRIES.md', entries)]:
        (ROOT / file).write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')
    for file in ('overview.json', 'trend.svg'):
        copyfile(SITE / file, ROOT / file)


if __name__ == '__main__':
    render()
