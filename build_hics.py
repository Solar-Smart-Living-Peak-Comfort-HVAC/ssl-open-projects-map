#!/usr/bin/env python3
"""Build workdrive_hics.json: PRJ key -> signed HIC (home improvement contract) in Zoho WorkDrive.

Input: the same WorkDrive folder scan that build_onelines.py uses:
  {"folders": {"PRJ-218": [{"id", "name"}, ...]},
   "listings": {"<folder id>": {"files": [{"id","name","is_folder","extn","permalink","modified","created","size"}, ...]}},
   "sub": {"<subfolder id>": {"parent", "files": [...]}}}
(team folders named "PRJ-xxx ..." plus workspace "PRJ-xxx-...-Attachments" folders, subfolders included).

Usage:
  python3 build_hics.py <scan.json>            # rewrite workdrive_hics.json
  python3 build_hics.py --merge <scan.json>    # update only the PRJ keys present in the scan; keep the rest

Rules:
- A candidate is a PDF whose name contains "HIC" as a word (e.g. "Garcia, Pablo HIC BATT (Cash).pdf").
  Completion certificates, report cards, and files marked OLD / do not use are ignored.
- Exactly one candidate -> chosen.
- Several candidates -> chosen only if workdrive_hic_overrides.json names the file for that PRJ;
  otherwise the project is left without a link and listed under "ambiguous".
- An override can also pick a reviewed file whose name does not say HIC, or set "skip" for a project
  whose folder copy is superseded or not the contract.
- Links are always the ordinary WorkDrive file URL https://workdrive.zoho.com/file/<id> (Zoho sign-in
  required). External/public share links are never used.
"""
import json, re, sys, os, datetime

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'workdrive_hics.json')
OVR = os.path.join(HERE, 'workdrive_hic_overrides.json')

def is_hic(f):
    n = (f.get('name') or '')
    if f.get('is_folder'):
        return False
    if not re.search(r'(^|[^a-z])hic([^a-z]|$)', n.lower()):
        return False
    if re.search(r'completion certificate|report card', n, re.I):
        return False
    if re.search(r'(^|[^a-z])old([^a-z]|$)|do not use', n, re.I):
        return False
    ext = (f.get('extn') or '').lower() or (n.lower().rsplit('.', 1)[-1] if '.' in n else '')
    return ext == 'pdf'

def walk(fid, listings, sub, path='', depth=0):
    out = []
    node = listings.get(fid) or sub.get(fid) or {}
    for f in node.get('files', []):
        if f.get('is_folder'):
            if depth < 6:
                out += walk(f['id'], listings, sub, path + '/' + (f.get('name') or ''), depth + 1)
        else:
            out.append(dict(f, path=path))
    return out

def file_url(fid):
    return f'https://workdrive.zoho.com/file/{fid}'

def main():
    args = sys.argv[1:]
    merge = '--merge' in args
    args = [a for a in args if a != '--merge']
    if len(args) != 1:
        print(__doc__); sys.exit(2)
    scan = json.load(open(args[0]))
    folders, listings, sub = scan['folders'], scan['listings'], scan.get('sub', {})
    overrides = json.load(open(OVR)).get('projects', {}) if os.path.exists(OVR) else {}
    prev = json.load(open(OUT)) if os.path.exists(OUT) else {}
    result = dict(prev.get('projects', {})) if merge else {}
    ambiguous = dict(prev.get('ambiguous', {})) if merge else {}
    missing = list(prev.get('missing', [])) if merge else []
    for prj, fl in folders.items():
        files, seen = [], set()
        for fo in fl:
            for f in walk(fo['id'], listings, sub):
                if f['id'] not in seen:
                    seen.add(f['id']); files.append(dict(f, folder=fo.get('name')))
        cands = [f for f in files if is_hic(f)]
        ov = overrides.get(prj)
        chosen, note = None, None
        if ov and ov.get('skip'):
            ambiguous[prj] = {'reason': ov.get('reason', 'skipped by override'),
                              'candidates': [c['name'] for c in cands]}
            result.pop(prj, None)
            if prj in missing: missing.remove(prj)
            continue
        if ov and ov.get('file_id'):
            chosen = next((f for f in files if f['id'] == ov['file_id']), None)
            if chosen is None:
                ambiguous[prj] = {'reason': 'override file_id not found in this scan',
                                  'candidates': [c['name'] for c in cands]}
                result.pop(prj, None)
                continue
            note = ov.get('reason')
        elif len(cands) == 1:
            chosen = cands[0]
        elif len(cands) > 1:
            ambiguous[prj] = {'reason': 'several HIC files; none chosen',
                              'candidates': [c['name'] for c in cands]}
            result.pop(prj, None)
            if prj in missing: missing.remove(prj)
            continue
        if chosen is None:
            result.pop(prj, None)
            ambiguous.pop(prj, None)
            if prj not in missing: missing.append(prj)
            continue
        ambiguous.pop(prj, None)
        if prj in missing: missing.remove(prj)
        entry = {
            'url': file_url(chosen['id']),
            'filename': chosen.get('name'),
            'file_id': chosen['id'],
            'updated_at': chosen.get('modified'),
            'folder': chosen.get('folder'),
            'candidates': len(cands),
        }
        if note:
            entry['note'] = note
        result[prj] = entry
    key = lambda k: -int(k.split('-')[1])
    result = dict(sorted(result.items(), key=lambda kv: key(kv[0])))
    ambiguous = dict(sorted(ambiguous.items(), key=lambda kv: key(kv[0])))
    missing = sorted(set(missing), key=key)
    json.dump({'generated': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
               'source': 'Zoho WorkDrive project folders (team folders + Zoho Projects workspace Attachments folders)',
               'pick_rule': 'PDF with HIC in the name; ignore OLD / completion certificate / report card; one candidate -> chosen; several -> override or ambiguous',
               'projects': result, 'ambiguous': ambiguous, 'missing': missing},
              open(OUT, 'w'), indent=1)
    print(f'{len(result)} projects with an HIC link; {len(ambiguous)} ambiguous; {len(missing)} with no HIC file -> {OUT}')
    for k, v in ambiguous.items():
        print('  ambiguous', k, '-', v['reason'], '-', '; '.join(v['candidates']))

if __name__ == '__main__':
    main()
