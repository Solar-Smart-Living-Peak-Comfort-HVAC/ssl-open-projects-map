#!/usr/bin/env python3
"""Build workdrive_onelines.json: PRJ key -> WorkDrive One Line file link.

Input: a JSON scan of the WorkDrive project folders, shaped like
  {"folders": {"PRJ-218": [{"id":..., "name":...}, ...]},
   "listings": {"<folder id>": {"files": [{"id","name","is_folder","extn","permalink","modified","created","size"}, ...]}},
   "sub": {"<subfolder id>": {"parent": "<folder id>", "files": [...]}}}
(the Dec 18, 2026 scan lives in /workspace/one-line-link/live-1218/: folder_map.json + listings.json).

Usage:
  python3 build_onelines.py <scan.json>            # rewrite workdrive_onelines.json
  python3 build_onelines.py --merge <scan.json>    # update only the PRJ keys present in the scan; keep the rest

Pick rule per project (Luke): prefer a stamped file, then the newer file; prefer PDF over .url / .vsd.
Ties (same modified time) fall back to the larger file.
"""
import json, re, sys, os, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'workdrive_onelines.json')
KEYS = ['one line', 'one-line', 'oneline', '1 line', '1-line', '1line', 'single line', 'single-line', 'sld', 'one_line']

def is_oneline(name):
    n = (name or '').lower()
    return any(k in n for k in KEYS)

def ext(f):
    e = (f.get('extn') or '').lower()
    if not e:
        m = re.search(r'\.([a-z0-9]+)$', (f.get('name') or '').lower())
        e = m.group(1) if m else ''
    if e == 'url' or (f.get('name') or '').lower().endswith('.url'):
        return 'url'
    return e

def parse_dt(s):
    # WorkDrive listing strings look like "Nov 24, 9:46 AM" (no year). Assume the current year,
    # or the previous year if that would put the date in the future.
    if not s:
        return datetime.datetime.min
    now = datetime.datetime.now()
    for fmt in ('%b %d, %Y, %I:%M %p', '%b %d, %I:%M %p'):
        try:
            d = datetime.datetime.strptime((s.strip() + f', {now.year}') if '%Y' not in fmt else s.strip(), fmt.replace('%b %d, %I', '%b %d, %Y, %I'))
            if '%Y' not in fmt:
                d = d.replace(year=now.year)
                if d > now + datetime.timedelta(days=2):
                    d = d.replace(year=now.year - 1)
            return d
        except ValueError:
            pass
    return datetime.datetime.min

def size_bytes(f):
    s = str(f.get('size') or '')
    m = re.match(r'([\d.]+)\s*(bytes|KB|MB|GB)?', s)
    if not m:
        return 0
    mult = {'bytes': 1, 'KB': 1024, 'MB': 1024**2, 'GB': 1024**3, None: 1}[m.group(2)]
    return float(m.group(1)) * mult

def walk(fid, listings, sub, path=''):
    out = []
    node = listings.get(fid) or sub.get(fid) or {}
    for f in node.get('files', []):
        if f.get('is_folder'):
            out += walk(f['id'], listings, sub, path + '/' + (f.get('name') or ''))
        else:
            out.append(dict(f, path=path))
    return out

def rank(f):
    e = ext(f)
    is_pdf = 1 if e == 'pdf' else 0
    stamped = 1 if 'stamp' in (f.get('name') or '').lower() else 0
    return (is_pdf, stamped, parse_dt(f.get('modified')), size_bytes(f))

def main():
    args = sys.argv[1:]
    merge = '--merge' in args
    args = [a for a in args if a != '--merge']
    if len(args) != 1:
        print(__doc__); sys.exit(2)
    scan = json.load(open(args[0]))
    folders, listings, sub = scan['folders'], scan['listings'], scan.get('sub', {})
    result = {}
    if merge and os.path.exists(OUT):
        result = json.load(open(OUT)).get('projects', {})
    found = 0
    for prj, fl in folders.items():
        files, seen = [], set()
        for fo in fl:
            for f in walk(fo['id'], listings, sub):
                if f['id'] not in seen and is_oneline(f.get('name')):
                    seen.add(f['id']); files.append(dict(f, folder=fo.get('name')))
        if not files:
            result.pop(prj, None) if merge else None
            continue
        best = max(files, key=rank)
        url = best.get('permalink') or f"https://workdrive.zoho.com/file/{best['id']}"
        result[prj] = {
            'url': url,
            'filename': best.get('name'),
            'file_id': best['id'],
            'updated_at': best.get('modified'),
            'folder': best.get('folder'),
            'candidates': len(files),
        }
        found += 1
    result = dict(sorted(result.items(), key=lambda kv: -int(kv[0].split('-')[1])))
    json.dump({'generated': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
               'source': 'Zoho WorkDrive project folders (team folders + Zoho Projects workspace Attachments folders)',
               'pick_rule': 'stamped first, then newer; PDF over .url/.vsd; tie -> larger file',
               'projects': result}, open(OUT, 'w'), indent=1)
    print(f'{found} projects with a One Line in this scan; {len(result)} total in {OUT}')

if __name__ == '__main__':
    main()
