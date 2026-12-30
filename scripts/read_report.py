#!/usr/bin/env python3
"""Turn government price reports in reports/ into data/gov/<date>.json.

Put the retail report in reports/ exactly as the government price portal gives it
(it is named .xls but is a web page inside). Any date works, one file per date.
"""
import html, json, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
GOV, REP, INDEX = (os.path.join(ROOT, *p) for p in (('data', 'gov'), ('reports',), ('data', 'index.json')))
clean = lambda x: ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', x)).split())

def read(path):
    s = open(path, encoding='utf-8', errors='replace').read(); t = clean(s)
    m = re.search(r'Date\s*(\d\d)/(\d\d)/(\d{4})', t)
    if not m: raise ValueError('no report date found')
    if not re.search(r'Retail\s+Prices', t, re.I): raise ValueError('not a retail report (the page compares retail prices)')
    rows = [[clean(c) for c in re.findall(r'(?is)<t[dh]\b[^>]*>(.*?)</t[dh]>', r)] for r in re.findall(r'(?is)<tr\b[^>]*>(.*?)</tr>', s)]
    head = next((r for r in rows if 'Potato' in r and 'Onion' in r), None)
    if not head: raise ValueError('no price table found')
    num = lambda x: float(x) if re.fullmatch(r'\d+(\.\d+)?', x) else None
    out, avg = {}, None
    for r in rows:
        if len(r) != len(head) or not r[0] or r[0] == head[0]: continue
        v = [num(x) for x in r[1:]]
        if r[0].startswith('Average'): avg = v
        elif not re.match(r'Maximum|Minimum|Modal', r[0]) and any(x is not None for x in v): out[r[0]] = v
    if avg is None or len(out) < 5: raise ValueError('the price table is incomplete')
    return {'date': f'{m[3]}-{m[2]}-{m[1]}', 'cols': head[1:], 'avg': avg, 'rows': out}

def main():
    os.makedirs(GOV, exist_ok=True); bad = 0
    for f in sorted(os.listdir(REP)) if os.path.isdir(REP) else []:
        if not f.lower().endswith(('.xls', '.html', '.htm')): continue
        try: r = read(os.path.join(REP, f))
        except ValueError as e: print(f'::error::{f}: {e}'); bad = 1; continue
        json.dump(r, open(os.path.join(GOV, r['date'] + '.json'), 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
        print(f"{f}: {r['date']}, {len(r['cols'])} items, {len(r['rows'])} states")
    try: idx = json.load(open(INDEX, encoding='utf-8'))
    except (OSError, ValueError): idx = {}
    idx['gov'] = sorted(f[:-5] for f in os.listdir(GOV) if re.fullmatch(r'\d{4}-\d\d-\d\d\.json', f))
    json.dump(idx, open(INDEX, 'w', encoding='utf-8'), separators=(',', ':'), sort_keys=True)
    return bad

if __name__ == '__main__': sys.exit(main())
