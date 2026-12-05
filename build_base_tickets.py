#!/usr/bin/env python3
"""Build base_tickets.json (the BASE Service layer of the map) from base_tickets_input.json.

Independent of build_data.py / projects.json: a Zoho Projects refresh never touches these files.
Usage:  python3 build_base_tickets.py [--no-fsm] [--input base_tickets_input.json]
  * geocodes each address (US Census, then Nominatim fallback), cached in base_geocache.json
  * verifies each pin lands inside the El Paso box; failures are written with lat/lng = null and listed
    in "geocode_failures" (never guessed)
  * best-effort READ-ONLY FSM lookup (zoho-fsm-mcp/fsm.py wo-get) for the open appointment on each WO;
    unavailable FSM => appointment = null
  * builds a "schedule" object (scheduled yes/no, date, tech, window, label, source):
      1. BOS state == Scheduled (plus scheduled_for when present)
      2. else an open (not completed/cancelled) FSM appointment
      3. else input schedule_sync from the Job Numbers BASE Service "Schedule Sync" column
    Display details prefer the FSM appointment when one exists (it has tech + window and is current
    even if BOS scheduled_for is stale).
  * sets bos = https://bos.basepowercompany.com/org/external/app/ssl/tickets/<key> from the ticket key
    (the page also builds this URL from the key if bos is missing, so refreshes keep the link)
  * carries companycam through from the input when it is an https://app.companycam.com/projects/<id> URL
    (so a morning refresh keeps the popup link; do not invent or overwrite it here)
No credentials are stored in this repo.
"""
import json, os, sys, time, subprocess, urllib.request, urllib.parse, re, datetime
from zoneinfo import ZoneInfo

HERE = os.path.dirname(os.path.abspath(__file__))
FSM = os.environ.get('FSM_CLI', '/workspace/zoho-fsm-mcp/fsm.py')
EP = (31.60, 32.00, -106.75, -106.15)  # lat min, lat max, lng min, lng max (El Paso)
UA = {'User-Agent': 'SSL-project-map/1.0 (luke internal)'}
TZ = ZoneInfo('America/Denver')
DONE_APPT = ('Completed', 'Cancelled', 'Canceled', 'Cannot Complete')
args = sys.argv[1:]
use_fsm = '--no-fsm' not in args
inp = args[args.index('--input') + 1] if '--input' in args else os.path.join(HERE, 'base_tickets_input.json')
gc_path = os.path.join(HERE, 'base_geocache.json')
gc = json.load(open(gc_path)) if os.path.exists(gc_path) else {}
in_ep = lambda la, ln: EP[0] <= la <= EP[1] and EP[2] <= ln <= EP[3]

def census(q):
    u = 'https://geocoding.geo.census.gov/geocoder/locations/onelineaddress?' + urllib.parse.urlencode(
        {'address': q, 'benchmark': 'Public_AR_Current', 'format': 'json'})
    r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30))
    m = r['result']['addressMatches']
    return ([m[0]['coordinates']['y'], m[0]['coordinates']['x'], 'census', m[0]['matchedAddress']] if m else None)

def nominatim(q):
    u = 'https://nominatim.openstreetmap.org/search?' + urllib.parse.urlencode(
        {'q': q, 'format': 'json', 'limit': 1, 'countrycodes': 'us', 'viewbox': '-106.75,32.0,-106.15,31.6', 'bounded': 1})
    r = json.load(urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=30)); time.sleep(1.1)
    return ([float(r[0]['lat']), float(r[0]['lon']), 'nominatim', r[0].get('display_name')] if r else None)

def geo(q):
    if q in gc and gc[q]: return gc[q]
    for fn in (census, nominatim):
        try: g = fn(q)
        except Exception as e: g = None
        if g and in_ep(g[0], g[1]): gc[q] = g; json.dump(gc, open(gc_path, 'w'), indent=1); return g
    return None

def clean_techs(s):
    if not s: return 'unassigned'
    s = str(s).strip().lstrip("'\"")
    out = []
    for raw in s.split(','):
        p = raw.strip().lstrip("'\"")
        if not p: continue
        lead = p.startswith('*') or re.search(r'\(\s*lead\s*\)', p, re.I)
        name = re.sub(r'\(\s*lead\s*\)', '', p.lstrip('*'), flags=re.I).strip(" ,")
        if name:
            out.append(name + (' (lead)' if lead else ''))
    out.sort(key=lambda n: (0 if '(lead)' in n else 1, n.lower()))
    return ', '.join(out) or 'unassigned'

def _time_part(s):
    m = re.search(r'(\d{1,2}:\d{2}\s*[AP]M(?:\s*[A-Z]{2,4})?)', s or '', re.I)
    if not m: return (s or '').strip()
    return re.sub(r'\b0(\d:)', r'\1', re.sub(r'\s+', ' ', m.group(1)).strip())

def window_of(start, end):
    a, b = _time_part(start), _time_part(end)
    def split_tz(x):
        m = re.search(r'\s*(MST|MDT|CST|CDT|PST|PDT|EST|EDT)$', x or '', re.I)
        if not m: return (x or '').strip(), ''
        return (x[:m.start()].strip(), m.group(1).upper())
    if a and b:
        at, az = split_tz(a); bt, bz = split_tz(b)
        tz = bz or az
        return f"{at} – {bt}" + (f" {tz}" if tz else '')
    return a or b or None

def parse_fsm_start(start):
    """Return (iso_date, date_label like 'Mon 12/7') from 'Mon 12/07 08:00 AM MST'."""
    if not start: return None, None
    m = re.search(r'([A-Za-z]{3})\s+(\d{1,2})/(\d{1,2})\s+', start)
    if not m: return None, None
    mon, day = int(m.group(2)), int(m.group(3))
    now = datetime.datetime.now(TZ)
    year = now.year
    try:
        d = datetime.date(year, mon, day)
    except ValueError:
        return None, None
    if (now.date() - d).days > 180:
        try: d = datetime.date(year + 1, mon, day)
        except ValueError: pass
    return d.isoformat(), f"{m.group(1)} {mon}/{day}"

def format_iso_date(iso):
    try:
        d = datetime.date.fromisoformat(iso)
    except Exception:
        return iso
    return f"{d.strftime('%a')} {d.month}/{d.day}"

def bos_scheduled(t):
    return str(t.get('state') or '').strip().lower() == 'scheduled'

def sync_text(t):
    s = t.get('schedule_sync')
    return s.strip() if isinstance(s, str) else ''

def sync_scheduled(s):
    if not s or s.lower() in ('unscheduled', 'none', 'n/a', '-', 'no'):
        return False
    return bool(re.match(r'scheduled\b', s, re.I))

def fsm_info_from_appt(a):
    if not a: return None
    start, end = a.get('start') or '', a.get('end') or ''
    iso, label = parse_fsm_start(start)
    tech = clean_techs(a.get('techs'))
    window = window_of(start, end)
    return {
        'date': iso,
        'date_label': label,
        'tech': tech,
        'window': window,
        'ap': a.get('ap'),
        'status': a.get('status'),
    }

def compute_schedule(t, finfo):
    """Preference: BOS Scheduled, else FSM open appointment, else schedule_sync.
    Display details prefer FSM when an open appointment exists."""
    sync = sync_text(t)
    bos = bos_scheduled(t)
    bos_date = (str(t.get('scheduled_for') or '').strip() or None)
    if bos_date and not re.match(r'\d{4}-\d{2}-\d{2}$', bos_date):
        bos_date = bos_date  # keep as-is if not ISO; format_iso_date will just echo
    if finfo:
        parts = ['Scheduled' + (f" {finfo['date_label']}" if finfo.get('date_label') else
                                (f" {format_iso_date(finfo['date'])}" if finfo.get('date') else ''))]
        if finfo.get('tech'): parts.append(finfo['tech'])
        if finfo.get('window'): parts.append(finfo['window'])
        return {
            'scheduled': True,
            'date': finfo.get('date'),
            'date_label': finfo.get('date_label'),
            'tech': finfo.get('tech'),
            'window': finfo.get('window'),
            'label': ' · '.join(p for p in parts if p),
            'source': 'fsm',
        }
    if bos:
        dl = format_iso_date(bos_date) if bos_date else None
        return {
            'scheduled': True,
            'date': bos_date,
            'date_label': dl,
            'tech': None,
            'window': None,
            'label': 'Scheduled' + (f" {dl}" if dl else ''),
            'source': 'bos',
        }
    if sync_scheduled(sync):
        return {
            'scheduled': True,
            'date': None,
            'date_label': None,
            'tech': None,
            'window': None,
            'label': sync,
            'source': 'sheet',
        }
    return {
        'scheduled': False,
        'date': None,
        'date_label': None,
        'tech': None,
        'window': None,
        'label': 'Unscheduled',
        'source': None,
    }

def appt(wo):
    """READ-ONLY. Returns (appointment_text, fsm_url, fsm_info_or_None)."""
    if not use_fsm or not wo or not str(wo).strip() or not os.path.exists(FSM):
        return None, None, None
    d = None
    err = None
    for attempt in range(2):
        try:
            raw = subprocess.run([sys.executable, FSM, 'wo-get', str(wo).strip(), '--no-transitions'],
                                 capture_output=True, text=True, timeout=90)
            if not raw.stdout.strip():
                err = (raw.stderr or 'empty stdout').strip() or f'exit {raw.returncode}'
                time.sleep(0.8); continue
            d = json.loads(raw.stdout)
            if isinstance(d, dict):
                break
            err = 'FSM response was not an object'; d = None
        except Exception as e:
            err = e; d = None; time.sleep(0.8)
    if not isinstance(d, dict):
        print(f'FSM lookup failed for {wo}: {err}', file=sys.stderr)
        return None, None, None
    ap = [a for a in (d.get('appointments') or []) if a.get('status') not in DONE_APPT]
    ap.sort(key=lambda a: a.get('start', ''))
    a = ap[0] if ap else None
    txt = None
    info = None
    if a:
        end = a.get('end') or ''
        end_short = end.split(' ', 2)[-1] if end else ''
        txt = f"{a.get('ap')} · {a.get('techs') or 'unassigned'} · {a.get('start')} – {end_short} ({a.get('status')})"
        info = fsm_info_from_appt(a)
    return txt, d.get('ui_url'), info

src = json.load(open(inp)); out = []; fails = []
for t in src['tickets']:
    o = dict(t); g = geo(t['address'])
    if g: o.update(lat=g[0], lng=g[1], geocode=g[2], matched_address=g[3])
    else: o.update(lat=None, lng=None, geocode=None); fails.append(t['key'])
    o['appointment'], o['fsm'], finfo = appt(t.get('wo'))
    o['schedule'] = compute_schedule(t, finfo)
    o['bos'] = ('https://bos.basepowercompany.com/org/external/app/ssl/tickets/' +
                urllib.parse.quote(str(t.get('key') or ''), safe='')) if t.get('key') else None
    cc = (t.get('companycam') or '').strip() if isinstance(t.get('companycam'), str) else ''
    o['companycam'] = cc if re.fullmatch(r'https://app\.companycam\.com/projects/\d+', cc) else None
    out.append(o)
json.dump({'generated': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'as_of': src.get('as_of'), 'tickets': out, 'geocode_failures': fails},
          open(os.path.join(HERE, 'base_tickets.json'), 'w'), indent=1)
n_sched = sum(1 for o in out if (o.get('schedule') or {}).get('scheduled'))
print(len(out), 'tickets;', sum(1 for o in out if o['lat']), 'mapped;', n_sched, 'scheduled;', 'failures:', fails)
