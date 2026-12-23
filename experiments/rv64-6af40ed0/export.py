"""Render GitHub tables from the static report. No guest or log parsing."""
import json
from pathlib import Path
from shutil import copyfile

ROOT = Path(__file__).resolve().parent


def render(root=ROOT):
    site = root / 'site'
    o = json.loads((site / 'overview.json').read_bytes())
    collection = o['collection_run']
    audit = o['fixed_baseline']
    audit_runs = (audit['baseline'], audit['latest_comparable']) if audit else ()
    entry_runs = tuple(dict.fromkeys(audit_runs)) if audit and collection == audit_runs[-1] else (collection,)
    states = {rid: json.loads((site / 'runs' / rid / 'results.json').read_bytes())['cases']
              for rid in dict.fromkeys((collection, *audit_runs))}
    head = ['# Pass rate by attempt', '',
            'Archive order. PASS is divided by each attempt’s planned entry total. Targeted rates are '
            'not full-suite results. Missing verdicts stay in the denominator; N/A means no usable entry verdicts.', '',
            '![Pass rate by attempt](trend.svg)', '',
            '| Attempt | Version | Scope | Evidence | PASS | Planned | Installed | Missing | Pass rate | Input changes from prior attempt |',
            '|---|---|---|---|---:|---:|---:|---:|---:|---|']
    changes = {'platform': 'Platform changed', 'profile': 'Profile changed',
               'inventory_changed': 'Inventory changed', 'test_definition': 'Test package changed'}
    for rid in o['trend']:
        row = o['runs'][rid]
        rate = f'{row["pass_rate"]:.2f}%' if row['pass_rate'] is not None else 'N/A'
        evidence = 'Complete' if row['complete'] and not row['missing'] else 'Incomplete'
        inputs = ', '.join(changes[k] for k in row['changes_since_previous']) or '—'
        head.append(f'| [{rid}](runs/{rid}/manifest.json) | {row["version"]} | {row["scope"].title()} | '
                    f'{evidence} | {row["counts"].get("PASS", 0)} | {row["denominator"]} | '
                    f'{row["installed"]} | {row["missing"]} | {rate} | {inputs} |')
    collection_label = 'latest complete full run' if o['latest_complete_full'] is not None else 'latest archived attempt'
    collection_note = ('No complete full run is available. Counts and entries cover only this attempt’s '
                       'selected entries, not a union of attempts or a complete full-suite result.'
                       if o['latest_complete_full'] is None else '')
    head.extend(['', f'## Collections in the {collection_label} · {collection}', ''])
    if collection_note:
        head.extend([collection_note, ''])
    statuses = ['PASS', 'FAIL', 'SKIP', 'TIMEOUT', 'XFAIL']
    statuses += sorted(set().union(*(r['counts'] for r in o['collections'].values())) - set(statuses))
    head += ['| # | Collection | ' + ' | '.join(statuses) + ' | Details |',
             '|---:|---|' + '---:|' * len(statuses) + '---|']
    entries = [f'# Registered entries · {" → ".join(entry_runs)}', '',
               'Line numbers refer to each decompressed `serial.txt.gz`. '
               'Use the static site for subtests, reasons and other attempts.', '']
    if collection_note:
        entries.extend([collection_note, ''])

    def append_collection(name, ids, rids, anchor):
        entries.extend([f'## {anchor}', '', f'**{name}** · [All collections](SUMMARY.md)', '',
                        '| Entry | ' + ' | '.join([*rids, *(f'{rid} lines' for rid in rids)]) + ' |',
                        '|---|' + '---|' * (2 * len(rids))])
        for key in ids:
            rows = [states[rid][key] for rid in rids]
            spans = [f'{e["start"]}–{e["end"]}' if e else '—' for e in (r['evidence'] for r in rows)]
            entries.append(f'| `{key}` | ' + ' | '.join([*(r['status'] for r in rows), *spans]) + ' |')
        entries.append('')

    for n, (name, row) in enumerate(sorted(o['collections'].items()), 1):
        numbers = ' | '.join(str(row['counts'].get(s, 0)) for s in statuses)
        head.append(f'| {n} | `{name}` | {numbers} | [Open](ENTRIES.md#c{n}) |')
        append_collection(name, row['ids'], entry_runs, f'c{n}')
    head += ['', '## Fixed-baseline audit', '']
    if audit:
        a, b = audit_runs
        head += [f'Baseline {a} · latest comparable {b} · fixed denominator: {audit["denominator"]} entries. '
                 f'PASS change: {audit["delta_pp"]:+.2f} percentage points.', '']
    else:
        head += ['Unavailable: no eligible complete full run can serve as a baseline. '
                 'The attempt table and collection results remain available; '
                 'no fixed-cohort comparison or gain is claimed.', '']
    head += ['[Audit and limitations](README.md) · [Source](overview.json)']
    if audit and collection != b:
        head += ['', '[Fixed-baseline entry pairs](ENTRIES.md#fixed-baseline-entry-pairs)']
        entries += ['## Fixed-baseline entry pairs', '', f'Baseline {a} → latest comparable {b}', '']
        by_collection = {}
        for cid in audit['fixed']:
            by_collection.setdefault(states[a][cid]['collection'], []).append(cid)
        for n, (name, ids) in enumerate(sorted(by_collection.items()), 1):
            append_collection(name, ids, (a, b) if a != b else (a,), f'audit-c{n}')
    for file, lines in [('SUMMARY.md', head), ('ENTRIES.md', entries)]:
        (root / file).write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')
    for file in ('overview.json', 'trend.svg'):
        copyfile(site / file, root / file)


if __name__ == '__main__':
    render()
