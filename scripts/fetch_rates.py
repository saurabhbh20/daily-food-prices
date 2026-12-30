#!/usr/bin/env python3
"""Collect egg, live-chicken and market vegetable rates for the website.

  python3 scripts/fetch_rates.py                     today's rates, and the last few days again
  python3 scripts/fetch_rates.py --since 2026-07-01  also fill in past days

Writes data/latest.json (newest good value for each place, with its date),
data/history/YYYY-MM.json (one entry per day) and data/index.json.
Only values that were read cleanly and passed the checks are used. If a site is
down or a price looks wrong, the last good value stays, with its own date.
Exit code 1: nothing could be read. 2: saved, but a site has failed 3 runs in a row.
"""
import html, json, os, re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone

TODAY = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data')
MON = {m: i + 1 for i, m in enumerate('jan feb mar apr may jun jul aug sep oct nov dec'.split())}
GP = 'https://growpoultry.in/broiler-rate/'
STATES = ('assam bihar chhattisgarh delhi gujarat haryana jharkhand kerala madhya-pradesh maharashtra '
          'odisha punjab rajasthan tamil-nadu uttar-pradesh uttarakhand').split()
URLS = {'necc': 'https://www.e2necc.com/home/eggprice', 'ec': 'https://eggandchickenrates.in/broiler-rate-today/',
        'wb': 'https://www.broilerbazar.in/broiler-rate/west-bengal', 'hood': 'https://thehoodapp.in/price',
        **{'gp-' + s: GP + s for s in STATES}, **{f'vf-{n}': f'https://www.vfpck.org/mwiseprice.asp?ID={n}' for n in (1, 5, 6, 9, 11, 13, 15, 16)}}
MARKET = {1: 'alappuzha', 5: 'thiruvananthapuram', 6: 'kochi', 9: 'kottayam', 11: 'malappuram', 13: 'palakkad', 15: 'kannur', 16: 'thrissur'}

def get(url, form=None):
    r = subprocess.run(['curl', '-sSL', '--fail', '-m', '20', '--retry', '2', '--compressed', '-A', 'Mozilla/5.0 (compatible; daily-price-page)', *(['--data', form] if form else []), url], capture_output=True)
    return r.stdout.decode('utf-8', 'replace') if r.returncode == 0 else ''

def text(s):
    s = re.sub(r'(?is)<(script|style|noscript)\b.*?</\1>', ' ', s)
    s = re.sub(r'(?i)<(br|/?p|/?div|/?li|/?h\d|/?tr|/?article|/?section)\b[^>]*>', '\n', s)
    s = html.unescape(re.sub(r'<[^>]+>', '', s)).replace('\xa0', ' ').replace('\u200c', '')
    return re.sub(r'\s*\n\s*', '\n', re.sub(r'[ \t\r]+', ' ', s))

def day(s):
    m = re.search(r'(\d{1,2}) ([A-Za-z]{3})[a-z]* (\d{4})', s or '')
    try: d = date(int(m[3]), MON[m[2].lower()], int(m[1]))
    except (TypeError, KeyError, ValueError): return None
    return d if TODAY - timedelta(days=30) <= d <= TODAY else None

out = {'eggs': {}, 'live': {}, 'area': {}, 'veg': {}}
notes, failed = [], []
hist = {}  # {'2026-12-30': {'e': eggs, 'c': city chicken, 'a': state chicken, 'w': West Bengal shops, 'h': Hyderabad shops, 'v': vegetables}}
def past(d, kind): return hist.setdefault(d if isinstance(d, str) else d.isoformat(), {}).setdefault(kind, {})

def ok(v, lo, hi): return all(lo <= x <= hi for x in v)
def live(kind, key, vals, d, src):
    vals = [float(v) for v in vals]
    if vals and d and ok(vals, 60, 250): out[kind][key] = [round(min(vals)), round(max(vals)), d.isoformat(), src]
def trim(v):
    v = sorted(map(float, v)); return v[1:-1] if len(v) >= 8 else v

def necc(s):
    m = re.search(r'selected="selected" value="(\d\d)">', s); y = re.search(r"selected=\"selected\" value='(\d{4})'", s)
    names = {'Ahmedabad': 'ahmedabad', 'Ajmer': 'ajmer', 'Bengaluru': 'bengaluru', 'Brahmapur': 'berhampur', 'Chennai': 'chennai', 'Chittoor': 'chittoor', 'Delhi': 'new-delhi', 'Hyderabad': 'hyderabad', 'Jabalpur': 'jabalpur', 'Kolkata': 'kolkata', 'Ludhiana': 'ludhiana', 'Mumbai': 'mumbai', 'Mysuru': 'mysuru', 'Namakkal': 'namakkal', 'Pune': 'pune', 'Raipur': 'raipur', 'Surat': 'surat', 'Vijayawada': 'vijayawada', 'Vizag': 'visakhapatnam', 'Warangal': 'warangal', 'Allahabad': 'prayagraj', 'Bhopal': 'bhopal', 'Indore': 'indore', 'Kanpur': 'kanpur', 'Luknow': 'lucknow', 'Lucknow': 'lucknow', 'Muzaffurpur': 'muzaffarpur', 'Muzaffarpur': 'muzaffarpur', 'Nagpur': 'nagpur', 'Patna': 'patna', 'Ranchi': 'ranchi', 'Varanasi': 'varanasi'}
    if not (m and y): return 0
    w = re.search(r'“(The daily egg prices suggested by NECC.*?)”', ' '.join(text(s).split()))
    if w: out['notice'] = w[1].strip()  # NECC asks anyone who shows its prices to show this text
    n = 0
    for row in re.findall(r'(?is)<tr\b.*?</tr>', s):
        c = [html.unescape(re.sub(r'<[^>]+>', '', x)).strip() for x in re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)]
        cid = names.get(c[0].split('(')[0].strip()) if c else None
        if not cid or len(c) < 32: continue
        got = []
        for i, v in enumerate(c[1:32], 1):
            if not re.fullmatch(r'\d{3,4}(\.\d+)?', v) or not 350 <= float(v) <= 1200: continue
            try: d = date(int(y[1]), int(m[1]), i)
            except ValueError: continue
            if d <= TODAY: got.append((i, float(v))); past(d, 'e')[cid] = round(float(v))
        if not got: continue
        d = date(int(y[1]), int(m[1]), got[-1][0]); n += 1
        if TODAY - timedelta(days=6) <= d: out['eggs'][cid] = [round(got[-1][1]), d.isoformat()]
    return n

def ec(s):
    t = text(s); d = day((re.search(r'Updated (\d{1,2} \w+ \d{4})', t) or [None, ''])[1])
    got = {a.strip(): float(b) for a, b in re.findall(r'\n([A-Z][A-Za-z ]+?) broiler rate today\n₹ ?(\d+(?:\.\d+)?) per kg', t)}
    for a in [a for a in got if a.endswith(' Kpfba')]: got.setdefault(a[:-6], got[a]); del got[a]
    if not d: return 0
    for a, b in got.items(): live('live', EC_ID.get(a, a.lower()), [b], d, 'ec')
    if len(got) >= 10:
        for st, v in ec_areas(got).items(): live('area', st, v, d, 'ec')
    return len(got)

EC_ID = {'Hubli': 'hubballi'}
def ec_areas(got):
    r = {}
    for st, cs in {'Andhra Pradesh': 'Vijayawada Visakhapatnam Guntur Nellore Kurnool Chittoor Anantapur Ongole Godavari', 'Telangana': 'Hyderabad Warangal Karimnagar Nizamabad Mahabubnagar', 'Karnataka': 'Bengaluru Mysuru Hubli Belagavi Hassan Kolar'}.items():
        v = [got[c] for c in cs.split() if c in got]
        if v: r[st] = v
    return r

def ec_day(d, s):
    s = s[:s.find('Layer cull bird rate')] if 'Layer cull bird rate' in s else s
    if f'Broiler rates, {d.day} {d:%B %Y}' not in ' '.join(text(s).split()).replace('Sept ', 'September '): return 0
    got = {}
    for row in re.findall(r'(?is)<tr\b.*?</tr>', s):
        c = [html.unescape(re.sub(r'<[^>]+>', '', x)).strip() for x in re.findall(r'(?is)<t[dh][^>]*>(.*?)</t[dh]>', row)]
        m = re.fullmatch(r'₹ ?(\d{2,3}(?:\.\d+)?)/kg', c[1]) if len(c) >= 2 else None
        if m and 60 <= float(m[1]) <= 250: got[c[0].split('(')[0].strip()] = float(m[1])
    for a in [a for a in got if a.endswith(' Kpfba')]: got.setdefault(a[:-6], got[a]); del got[a]
    for a, b in got.items(): past(d, 'c')[EC_ID.get(a, a.lower())] = [round(b), round(b), 'ec']
    for st, v in ec_areas(got).items() if len(got) >= 10 else (): past(d, 'a')[st] = [round(min(v)), round(max(v)), 'ec']
    return len(got)

def wb(s):
    t = text(s); d = day((re.search(r'\(WBPF\) for (\d{1,2} \w+ \d{4})', t) or [None, ''])[1])
    v = {}
    for row in re.findall(r'(?is)<tr\b.*?</tr>', s):
        c = [html.unescape(re.sub(r'<[^>]+>', '', x)).strip() for x in re.findall(r'(?is)<t[dh][^>]*>(.*?)</t[dh]>', row)]
        if len(c) == 5 and re.fullmatch(r'₹?\d{3}', c[4]):
            for name in ('Kolkata', 'Howrah', 'Darjeeling', 'Paschim Bardhaman'):
                if c[0].startswith(name): v[name] = float(c[4].strip('₹'))
            v.setdefault('_' + c[0], float(c[4].strip('₹')))
    a = [x for k, x in v.items() if k[0] == '_']
    if not d or len(a) < 15 or not ok(a, 120, 500) or not all(n in v for n in ('Kolkata', 'Howrah', 'Darjeeling', 'Paschim Bardhaman')): return 0  # all share one date
    a.sort()
    out['wb'] = {'d': d.isoformat(), 'lo': round(a[0]), 'mid': round(a[len(a) // 2]), 'hi': round(a[-1]),
                 'c': {i: round(v[n]) for n, i in {'Kolkata': 'kolkata', 'Howrah': 'howrah', 'Darjeeling': 'siliguri', 'Paschim Bardhaman': 'asansol'}.items() if n in v}}
    return len(a)

def hood(s):
    t = text(s); d = day((re.search(r'Updated (\d{1,2} \w+ \d{4})', t) or [None, ''])[1]); h = {}
    pat = r'%s[^₹]{0,40}typical ₹([\d,]+) per %s \(₹([\d,]+) – ₹([\d,]+)\)[^·]{0,60}· (\d+) shops?'
    for k, a, u, lo, hi in (('chicken', r'Chicken curry cut \(skinless\)', 'kg', 120, 600), ('eggs', r'White eggs', 'dozen', 45, 200)):
        m = re.search(pat % (a, u), t.replace('\n', ' '))
        if m and d:
            mid, l, x, n = (int(g.replace(',', '')) for g in m.groups())
            if l <= mid <= x and ok([mid], lo, hi) and n >= 2: h[k] = [l, mid, x, n]
    if len(h) == 2: out['hyd'] = {'d': d.isoformat(), **h}  # both or neither: they share one date
    veg = {}
    for m in re.finditer(r'\n(Tomato|Onion|Potato) price today in Hyderabad[^₹]{0,40}typical ₹(\d+) per kg \(₹(\d+) – ₹(\d+)\)', t): veg[m[1].lower()] = [int(m[3]), int(m[2]), int(m[4])]
    names = {'Brinjal': 'brinjal', 'Lady finger': 'okra', 'Green chilli': 'chilli', 'Carrot': 'carrot', 'Cabbage': 'cabbage', 'Cauliflower': 'cauliflower', 'Beans': 'beans', 'Ginger': 'ginger'}
    for a, b in re.findall(r'\n([A-Z][a-z ]+?) ?₹(\d+)/kg', t):
        if a in names: veg[names[a]] = [int(b)] * 3
    vegetables('hyderabad', veg, d, 'hood')
    return len(h)

def vegetables(city, veg, d, src):
    veg = {k: v for k, v in veg.items() if ok(v, 5, 700) and v[0] <= v[1] <= v[2]}
    if d and len(veg) >= 4: out['veg'][city] = {'d': d.isoformat(), 'src': src, 'p': veg}
    return len(veg)

def kerala(n, s):
    got = {}
    for row in re.findall(r'(?is)<tr\b.*?</tr>', s):
        c = [' '.join(html.unescape(re.sub(r'<[^>]+>', '', x)).split()) for x in re.findall(r'(?is)<td[^>]*>(.*?)</td>', row)]
        if len(c) == 5 and all(re.fullmatch(r'\d+(\.\d+)?', x) for x in c[1:]):
            v = float(c[4]) or float(c[2])  # two pairs of wholesale and retail: outside produce, then local
            if v: got[c[0]] = round(v)
    m = re.search(r'Date: ?([A-Z][a-z]+) (\d{1,2}), (\d{4})', ' '.join(text(s).split()))
    want = {'tomato': ['Tomato'], 'onion': ['Onion (big)'], 'potato': ['Potato'], 'brinjal': ['Brinjal Purple Round', 'Brinjal Purple Long'], 'okra': ['Bhindi'], 'cabbage': ['Cabbage'], 'cauliflower': ['Cauliflower'], 'carrot': ['Carrot'], 'beans': ['French Beans'], 'chilli': ['Green Chilli (Big)', 'Green Chilli (Small)'], 'ginger': ['Ginger']}
    veg = {k: [got[x]] * 3 for k, names in want.items() for x in names[:1] + [y for y in names[1:] if names[0] not in got] if x in got}
    return vegetables(MARKET[n], veg, day(f'{m[2]} {m[1]} {m[3]}') if m else None, 'vf')

NUM = r'\s*(?:[-–=:.]\s*)+(\d{2,3}(?:\.\d+)?)'
def grow(st, s):
    cards = []
    for a in re.findall(r'(?is)<article class="rate-card">(.*?)</article>', s):
        a = re.sub(r'(?is)<a\b[^>]*rate-more.*?</a>', '', a)
        title = html.unescape(re.sub(r'<[^>]+>', '', (re.search(r'(?is)<h3>(.*?)</h3>', a) or ['', ''])[1])); title = ' '.join(title.split())
        d = day((re.search(r'<strong>(.*?)</strong>', a) or ['', ''])[1])
        body = text(a[a.find('rate-body'):]).split('>', 1)[-1] if 'rate-body' in a else ''
        if d and body: cards.append((d, title, body))
    def card(t):  # newest card with exactly this title
        c = [x for x in cards if x[1] == t]; return max(c, key=lambda x: x[0]) if c else (None, t, '')
    def city(t, name): d, _, b = card(t); return re.findall(r'(?i)' + name + NUM, b), d
    def put(cid, t, name): v, d = city(t, name); live('live', cid, v[:1], d, 'gp')
    def area(state, t, pat=r'(?m)' + NUM, cut=False):
        ts = [t] if isinstance(t, str) else t; v, ds = [], []
        for x in ts:
            d, _, b = card(x); g = [n for n in re.findall(pat, b) if 60 <= float(n) <= 250]
            if g: v += g; ds.append(d)
        if v: live('area', state, trim(v) if cut else v, min(ds), 'gp')
    if st == 'delhi': area('Delhi', 'Delhi (Genaral) Rate')
    if st == 'assam': area('Assam', 'Assam IB-Mota')
    if st == 'jharkhand': put('ranchi', 'Jharkhand IB Rate', 'Ranchi'); area('Jharkhand', 'Jharkhand IB Rate')
    if st == 'uttarakhand': put('dehradun', 'IB Uttarakhand Rate', 'Dehradun'); area('Uttarakhand', 'IB Uttarakhand Rate')
    if st == 'bihar':
        d, _, b = card('Bihar Patana Mandi Rates'); live('live', 'patna', re.findall(NUM, b), d, 'gp')
        area('Bihar', ['Bihar Hajipur Farm Gate', 'Bihar wholesale Rates', 'Bihar Poultry Farmer Association Rate'])
    if st == 'chhattisgarh': area('Chhattisgarh', 'Chattisgad Rate Integration rate', r'(?:2600|2100|1600)\+ ?: ?(\d{2,3})')
    if st == 'gujarat':
        f = 'GUJARAT BROILER FARMER ASSOCIATION RATE'
        put('ahmedabad', f + '2', 'Ramol Depot'); put('vadodara', f, 'Baroda'); area('Gujarat', [f, f + '2', 'WANKANER MOTA', 'GUJARAT-MOTA RATE'])
    if st == 'haryana': area('Haryana', ['Hariyana Selling Rate', 'Hariyana ( PFI )Rate'], r'-\s*(\d{3})')
    if st == 'kerala':
        c = [x for x in cards if re.search(r'Kannur', x[2])]
        if c: d, t, b = max(c, key=lambda x: x[0]); live('live', 'kannur', re.findall(r'Kannur' + NUM, b)[:1], d, 'gp')
        v = [(d, n) for d, t, b in cards for n in re.findall(r'(?:MOTA|Mota|Kasaragod|Kannur)\s*[-–:]?\s*(\d{3})\s*\(', b)]
        if v: d = max(x[0] for x in v); live('area', 'Kerala', [n for x, n in v if x == d], d, 'gp')
    if st == 'madhya-pradesh':
        t = 'Madhya Pradesh Simaran Rate'; put('indore', t, 'Indore'); put('bhopal', t, 'Bhopal'); put('jabalpur', 'Madhya Pradesh Genaral Rate', 'Jabalpur'); area('Madhya Pradesh', t)
    if st == 'maharashtra':
        put('nagpur', 'MAHARASHTRA BARAMATI AGRO MOTA RATE', 'नागपूर')
        d, _, b = card('MAHARASHTRA BARAMATI AGRO FINAL RATE'); live('live', 'kolhapur', re.findall(r'कोल्हापूर\s*(\d{2,3})', b)[:1], d, 'gp')
    if st == 'odisha':
        t = 'Orissa Broilers Shalimar Rate'
        for i, n in (('bhubaneswar', 'Bhubneshwar'), ('cuttack', 'Cuttack'), ('berhampur', 'Brahmapur')): put(i, t, n)
        area('Odisha', t, cut=True)
    if st == 'punjab':
        t = 'PUNJAB BROILER BOARD RATES SUGGESTED RATES ARE'; put('ludhiana', t, 'MOTA'); area('Punjab', t)
    if st == 'rajasthan':
        t = 'Rajasthan Simran -Mota'; put('jaipur', t, 'Jaipur'); put('ajmer', t, 'Ajmer'); area('Rajasthan', t, cut=True)
    if st == 'tamil-nadu':
        t = 'Tamil Nadu Vencobb-Mota'
        for i, n in (('coimbatore', 'Covai'), ('madurai', 'Madurai'), ('salem', 'Salem'), ('tiruchirappalli', 'Trichy')): put(i, t, n)
        v, d = city(t, 'Pondy'); live('area', 'Puducherry', v[:1], d, 'gp'); area('Tamil Nadu', t, r'(?m)^(?!Pondy)[A-Z][a-z]+' + NUM, True)
    if st == 'uttar-pradesh':
        d, _, b = card('Uttar Pradesh General rate'); cur, by = None, {}
        for l in b.split('\n'):
            n = re.search(r'(?:Tandoor|Mota)\s*[-–]\s*(\d{2,3})', l)
            if n and cur: by.setdefault(cur, []).append(n[1])
            elif re.fullmatch(r'\*? ?[A-Z][a-z]+ ?', l): cur = l.strip('* ')
        for n, i in {'Allahabad': 'prayagraj', 'Gorakhpur': 'gorakhpur', 'Kanpur': 'kanpur', 'Lucknow': 'lucknow', 'Varanasi': 'varanasi'}.items(): live('live', i, by.get(n, []), d, 'gp')
        live('area', 'Uttar Pradesh', [x for v in by.values() for x in v], d, 'gp')
    return len(cards)

def load(name, empty):
    try: return json.load(open(os.path.join(DATA, name), encoding='utf-8'))
    except (OSError, ValueError): return empty

def save(name, v):
    p = os.path.join(DATA, name); os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.tmp', 'w', encoding='utf-8') as f: json.dump(v, f, ensure_ascii=False, separators=(',', ':'), sort_keys=True); f.write('\n')
    os.replace(p + '.tmp', p)

def main():
    since = date.fromisoformat(sys.argv[sys.argv.index('--since') + 1]) if '--since' in sys.argv else TODAY - timedelta(days=3)
    days = [since + timedelta(days=i) for i in range((TODAY - since).days + 1)]
    months = sorted({(d.year, d.month) for d in days} - {(TODAY.year, TODAY.month)})
    with ThreadPoolExecutor(5) as ex:
        pages = ex.map(get, URLS.values())
        old_eggs = ex.map(lambda m: get(URLS['necc'], f'ddlMonth={m[1]:02d}&ddlYear={m[0]}&rblReportType=DailyReport&btnReport=Get+Sheet'), months)
        old_birds = ex.map(lambda d: get(f'https://eggandchickenrates.in/broiler-rate/date/{d}/'), days)
        pages, old_eggs, old_birds = dict(zip(URLS, pages)), list(old_eggs), list(old_birds)
    for s in old_eggs: necc(s)
    birds = sum(ec_day(d, s) > 0 for d, s in zip(days, old_birds))
    for k, s in pages.items():
        try: n = {'necc': necc, 'ec': ec, 'wb': wb, 'hood': hood}[k](s) if k in ('necc', 'ec', 'wb', 'hood') else kerala(int(k[3:]), s) if k[:2] == 'vf' else grow(k[3:], s)
        except Exception as e: n = 0; notes.append(f'{k}: {type(e).__name__} {e}')
        if n < {'necc': 15, 'ec': 10, 'hood': 2}.get(k, 1): failed.append(k)
    vf = [k for k in failed if k.startswith('vf-')]  # a market or two skipping a day is normal
    if vf: notes.append(f'{len(vf)} Kerala market(s) not posted yet'); failed[:] = [k for k in failed if k not in vf] + (['vfpck'] if len(vf) > 5 else [])
    mh = [out['live'][c] for c in ('mumbai', 'pune', 'nashik', 'nagpur') if c in out['live']]
    if len(mh) > 1: out['area']['Maharashtra'] = [min(x[0] for x in mh), max(x[1] for x in mh), min(x[2] for x in mh), 'ec']
    last = load('latest.json', {})
    # Hold back a value that jumped over 35% within 5 days, and never go back in time.
    changed = 0
    for kind, at in (('eggs', 1), ('live', 2), ('area', 2)):
        for key, v in list(out[kind].items()):
            p = last.get(kind, {}).get(key)
            if p:
                gap = (date.fromisoformat(v[at]) - date.fromisoformat(p[at])).days
                if gap < 0: del out[kind][key]; continue
                if gap <= 5 and any(abs(v[i] / p[i] - 1) > .35 for i in range(at)):
                    notes.append(f'held {kind} {key}: {p[0]} -> {v[0]}'); del out[kind][key]
                    hist.get(v[at], {}).get({'eggs': 'e', 'live': 'c', 'area': 'a'}[kind], {}).pop(key, None); continue
            changed += v != p
    for key, mid in (('wb', lambda x: x['mid']), ('hyd', lambda x: x['chicken'][1])):
        v, p = out.get(key), last.get(key)
        if not v: continue
        if p and v['d'] < p['d']: del out[key]
        elif p and abs(mid(v) / mid(p) - 1) > .35 and (date.fromisoformat(v['d']) - date.fromisoformat(p['d'])).days <= 5: notes.append(f'held {key}: {mid(p)} -> {mid(v)}'); del out[key]
        else: changed += v != p
    for city, v in list(out['veg'].items()):  # vegetables can move fast: hold only a jump of 2.5 times or more
        p = last.get('veg', {}).get(city)
        if p and v['d'] < p['d']: del out['veg'][city]; continue
        near = p and (date.fromisoformat(v['d']) - date.fromisoformat(p['d'])).days <= 5
        moves = sorted(v['p'][k][1] / p['p'][k][1] for k in v['p'] if k in p['p']) if near else []
        if moves and not .6 < moves[len(moves) // 2] < 1.6: notes.append(f'held all vegetables for {city}'); del out['veg'][city]; continue
        for k in list(v['p']):
            if near and k in p['p'] and not .4 < v['p'][k][1] / p['p'][k][1] < 2.5: notes.append(f"held {city} {k}: {p['p'][k][1]} -> {v['p'][k][1]}"); del v['p'][k]
        changed += v != p
    total = sum(len(out[k]) for k in ('eggs', 'live', 'area', 'veg')) + ('wb' in out) + ('hyd' in out)
    print(f"{TODAY}: {len(out['eggs'])} egg rates, {len(out['live'])} city and {len(out['area'])} state chicken rates, vegetables for {len(out['veg'])} cities; {changed} changed. Past days read: {birds} of {len(days)}")
    print('sources that failed:', ', '.join(failed) or 'none'); print('notes:', '; '.join(notes) or 'none')
    if not total: print('NOTHING USABLE: nothing saved'); return 1
    # Each value also goes into the history of its own date. The daily chicken site wins over the slower one.
    for kind, h in (('live', 'c'), ('area', 'a')):
        for key, (lo, hi, d, src) in out[kind].items():
            if src == 'ec' or past(d, h).get(key, [0, 0, 'gp'])[2] == 'gp': past(d, h)[key] = [lo, hi, src]
    for city, v in out['veg'].items(): past(v['d'], 'v')[city] = {'src': v['src'], **v['p']}
    if 'wb' in out: past(out['wb']['d'], 'w').update({k: v for k, v in out['wb'].items() if k != 'd'})
    if 'hyd' in out: past(out['hyd']['d'], 'h').update({k: v for k, v in out['hyd'].items() if k != 'd'})
    for mo in sorted({d[:7] for d in hist}):
        f = load(f'history/{mo}.json', {})
        for d in (d for d in hist if d[:7] == mo):
            for kind, vals in hist[d].items():
                cell = f.setdefault(d, {}).setdefault(kind, {})
                for key, v in vals.items():
                    if kind in 'ca' and v[2] == 'gp' and cell.get(key, v)[2] == 'ec': continue
                    mid = lambda x: x if isinstance(x, (int, float)) else x[0] if isinstance(x, list) else None
                    if kind in 'eca' and key in cell and abs(mid(v) / mid(cell[key]) - 1) > .35: continue
                    cell[key] = v
        save(f'history/{mo}.json', f)
    new = {**last, 'at': TODAY.isoformat(), **{k: out[k] for k in ('wb', 'hyd', 'notice') if k in out}}
    for k in ('eggs', 'live', 'area', 'veg'): new[k] = {**last.get(k, {}), **out[k]}
    new['failing'] = {k: last.get('failing', {}).get(k, 0) + 1 for k in failed}
    save('latest.json', new)
    have = sorted(f[:-5] for f in os.listdir(os.path.join(DATA, 'history')) if re.fullmatch(r'\d{4}-\d\d\.json', f))
    save('index.json', {**load('index.json', {}), 'from': min(load(f'history/{have[0]}.json', {})), 'to': TODAY.isoformat()})
    stuck = [k for k, n in new['failing'].items() if n >= 3]
    if stuck: print('NEEDS A FIX: failed 3 runs in a row:', ', '.join(stuck)); return 2
    return 0

if __name__ == '__main__': sys.exit(main())
