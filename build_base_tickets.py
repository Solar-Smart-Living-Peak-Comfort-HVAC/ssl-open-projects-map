#!/usr/bin/env python3
"""Build base_tickets.json (the BASE Service layer of the map) from base_tickets_input.json.

Independent of build_data.py / projects.json: a Zoho Projects refresh never touches these files.
Usage:  python3 build_base_tickets.py [--no-fsm] [--input base_tickets_input.json]
  * geocodes each address (US Census, then Nominatim fallback), cached in base_geocache.json
  * verifies each pin lands inside the El Paso box; failures are written with lat/lng = null and listed
    in "geocode_failures" (never guessed)
  * best-effort READ-ONLY FSM lookup (zoho-fsm-mcp/fsm.py wo-get) for the open appointment on each WO;
    unavailable FSM => appointment = null (page shows "unscheduled")
  * sets bos = https://bos.basepowercompany.com/org/external/app/ssl/tickets/<key> from the ticket key
    (the page also builds this URL from the key if bos is missing, so refreshes keep the link)
  * carries companycam through from the input when it is an https://app.companycam.com/projects/<id> URL
    (so a morning refresh keeps the popup link; do not invent or overwrite it here)
No credentials are stored in this repo.
"""
import json, os, sys, time, subprocess, urllib.request, urllib.parse, re
HERE = os.path.dirname(os.path.abspath(__file__))
FSM = os.environ.get('FSM_CLI', '/workspace/zoho-fsm-mcp/fsm.py')
EP = (31.60, 32.00, -106.75, -106.15)  # lat min, lat max, lng min, lng max (El Paso)
UA = {'User-Agent': 'SSL-project-map/1.0 (luke internal)'}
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

def appt(wo):
    if not use_fsm or not os.path.exists(FSM): return None, None
    try:
        d = json.loads(subprocess.run([sys.executable, FSM, 'wo-get', wo, '--no-transitions'], capture_output=True, text=True, timeout=90).stdout)
    except Exception: return None, None
    ap = [a for a in d.get('appointments', []) if a.get('status') not in ('Completed', 'Cancelled', 'Canceled', 'Cannot Complete')]
    ap.sort(key=lambda a: a.get('start', ''))
    a = ap[0] if ap else None
    txt = None
    if a: txt = f"{a['ap']} · {a.get('techs') or 'unassigned'} · {a['start']} – {a['end'].split(' ',2)[-1] if a.get('end') else ''} ({a.get('status')})"
    return txt, d.get('ui_url')

src = json.load(open(inp)); out = []; fails = []
for t in src['tickets']:
    o = dict(t); g = geo(t['address'])
    if g: o.update(lat=g[0], lng=g[1], geocode=g[2], matched_address=g[3])
    else: o.update(lat=None, lng=None, geocode=None); fails.append(t['key'])
    o['appointment'], o['fsm'] = appt(t['wo'])
    o['bos'] = ('https://bos.basepowercompany.com/org/external/app/ssl/tickets/' +
                urllib.parse.quote(str(t.get('key') or ''), safe='')) if t.get('key') else None
    cc = (t.get('companycam') or '').strip() if isinstance(t.get('companycam'), str) else ''
    o['companycam'] = cc if re.fullmatch(r'https://app\.companycam\.com/projects/\d+', cc) else None
    out.append(o)
json.dump({'generated': time.strftime('%Y-%m-%dT%H:%M:%S%z'), 'as_of': src.get('as_of'), 'tickets': out, 'geocode_failures': fails},
          open(os.path.join(HERE, 'base_tickets.json'), 'w'), indent=1)
print(len(out), 'tickets;', sum(1 for o in out if o['lat']), 'mapped;', 'failures:', fails)
