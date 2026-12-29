# SSL open Zoho Projects map
Static site: `index.html` loads `projects.json` (re-checked every 30 min, cache-busted).
Live refresh: regenerate `projects.json` from Zoho Projects (get_projects_list, portal 699799171) + CompanyCam (list_projects) with `build_data.py <zoho_list_dump>` and push; the page picks up the new file on its next refresh. No credentials live in this repo.

## Refresh
Run `python3 build_data.py` (needs Zoho/CompanyCam access on the box; no secrets are stored in this repo), then commit and push the updated `projects.json`. Pages redeploys automatically.

## One Line links (Zoho WorkDrive)
Project popups show a purple **One Line** button (bottom row, right edge, opposite Directions) only when the project has `one_line_url` in `projects.json`. These links come straight from the WorkDrive project folders, not from a Zoho Projects field.
- `workdrive_onelines.json` maps each PRJ key to its chosen One Line file: `{url, filename, file_id, updated_at, folder, candidates}`. It is built from a WorkDrive folder scan by `build_onelines.py`.
- `python3 build_onelines.py <scan.json>` rewrites the file from a full scan. Add `--merge` to update only the PRJ keys in the scan and keep the rest. Scan format: `{"folders": {"PRJ-218": [{"id", "name"}, ...]}, "listings": {"<folder id>": {"files": [...]}}, "sub": {"<subfolder id>": {"parent", "files": [...]}}}` (WorkDrive team folders named `PRJ-xxx ...` plus workspace `PRJ-xxx-...-Attachments` folders, subfolders included).
- Pick rule when a folder has several one-line files: stamped first, then newer; PDF over `.url` / `.vsd`; same modified time -> larger file.
- `build_data.py` merges `one_line_url` and `one_line_name` (the filename, shown as the button tooltip) into each project. If `workdrive_onelines.json` is missing, it keeps the values already in `projects.json`.

## HIC links (Zoho WorkDrive)
Project popups show a teal **HIC** button directly under the purple **One Line** button, on the same row as **FSM WO**, only when the project has `hic_url` in `projects.json` **and** its Zoho status is `09. WO In Progress` or an earlier numbered stage (`00`–`09`). Later stages keep the link in the data but do not show the button, so a project that moves back into scope shows it again. There is no HIC marker badge, list pill, legend entry, or filter.
- `workdrive_hics.json` maps each PRJ key to its chosen HIC file: `{url, filename, file_id, updated_at, folder, candidates}`, plus `ambiguous` and `missing` lists. It is built by `build_hics.py` from the **same** WorkDrive folder scan used for One Line links.
- `python3 build_hics.py <scan.json>` rewrites the file. Add `--merge` to update only the PRJ keys in the scan and keep the rest.
- A candidate is a PDF in the project's own WorkDrive folder (subfolders included) whose name contains `HIC` as a word, e.g. `Garcia, Pablo HIC BATT (Cash).pdf`. Files marked OLD / do not use, completion certificates, and report cards are ignored.
- One candidate is chosen. Several candidates are left unlinked and listed under `ambiguous` unless `workdrive_hic_overrides.json` names the reviewed file. An override can also `skip` a project whose folder copy is superseded.
- Links are always the ordinary file URL `https://workdrive.zoho.com/file/<id>`, which requires a Zoho sign-in. Never use an external/public share link, and never commit contract PDFs.
- `build_data.py` merges `hic_url` and `hic_name` (the filename, shown as the button tooltip) into each project. If `workdrive_hics.json` is missing, it keeps the values already in `projects.json`.

### Keeping HIC links current (same run as the One Line refresh)
The regular data refresh already scans the WorkDrive project folders into `scan.json` and runs `build_onelines.py` on it. That One Line step does **not** write HIC links. After the scan is saved, also run:

```bash
cd /workspace/ssl-map
python3 build_hics.py --merge <scan.json>
python3 build_data.py <zoho_list_dump>
```

Use `--merge` so projects that are not open (and therefore not in the scan) keep their stored link. Review any `ambiguous` lines the script prints. Do not link a file that is not in that project's own folder.

## BASE Service layer (Base Power BOS tickets)
Separate from the Zoho Projects data so a `build_data.py` refresh never touches it.
- `base_tickets_input.json` — the open BOS tickets. Replace it from the BOS *Created* and *Scheduled* lists + 2026 Job Numbers BASE Service tab. `customer` must be first and last name; prefer the FSM work-order contact if the sheet is abbreviated or disagrees (e.g. sheet "DevMoor" vs FSM "Roger De Moor"). Optional `companycam` is an `https://app.companycam.com/projects/<id>` URL; keep it when refreshing the list, and only add or change it on a confident CompanyCam match of customer name **and** street address (skip if unsure).
- `python3 build_base_tickets.py` — geocodes (US Census, Nominatim fallback; cached in `base_geocache.json`; pins must land in the El Paso box or are left unmapped and listed in `geocode_failures`), does a read-only FSM lookup for each WO's open appointment (`--no-fsm` to skip), writes `bos` as `https://bos.basepowercompany.com/org/external/app/ssl/tickets/<key>`, carries `companycam` through from the input when it is a valid CompanyCam project URL, and writes `base_tickets.json`. The page also builds that BOS URL from the key if `bos` is missing.
- `index.html` loads `base_tickets.json` next to `projects.json`; it adds the **BASE (n)** chip to *Work type* (teal hexagon pins, red ring = overdue, gold check badge = scheduled) and a **BASE schedule** filter (All / Scheduled / Unscheduled). BASE counts in **All** but not in EE/HVAC/Both/EV. Each popup has a **Schedule** line (date, tech, and window when known, or Unscheduled), a **BOS ticket** link (new tab) plus **FSM WO** and **Directions**; a **CompanyCam** button appears only when `companycam` is set. The key in the side list is the same BOS link.

### BASE data refresh (automated routine)
Working directory: `/workspace/ssl-map` (clone of `Solar-Smart-Living-Peak-Comfort-HVAC/ssl-open-projects-map`, branch `main`). Do not run this as part of the Zoho `build_data.py` refresh; keep the commits separate. `build_data.py` must not add, delete, or overwrite the BASE files.

```bash
cd /workspace/ssl-map
git pull --rebase
# Edit base_tickets_input.json from:
#   1. BOS Created and Scheduled lists:
#      https://bos.basepowercompany.com/org/external/app/ssl/tickets?states=CREATED
#      https://bos.basepowercompany.com/org/external/app/ssl/tickets?states=SCHEDULED
#      (key, state, address, title, priority, due date, scheduled date)
#      Scheduled tickets stay on the map; do not drop them just because they left Created.
#      Set state to Created or Scheduled. When Scheduled, set scheduled_for to the
#      BOS date as YYYY-MM-DD and update it if BOS reschedules (do not leave a stale date).
#      Do not append " (Scheduled Mon D)" to title; the popup has a Schedule line and
#      the page strips any leftover suffix.
#   2. 2026 Job Numbers, BASE Service tab (SVC Job #, WO, customer).
#      Also copy the Schedule Sync column into each ticket's schedule_sync field,
#      matched by Key in column A. Find the column by its header ("Schedule Sync"),
#      not by letter. Values look like "Scheduled 12/7 Mike Rivera 8–10 AM" or
#      "Unscheduled". Omit the field if the cell is blank. This is fallback only
#      when BOS is not Scheduled and FSM has no open appointment.
#   3. Full customer first+last name from FSM, read-only:
#        python3 /workspace/zoho-fsm-mcp/fsm.py wo-get <WO> --no-transitions
#      Use the `customer` field on the work order. Prefer FSM if the sheet disagrees.
#      If a first name cannot be found, leave the surname and report it. Do not guess.
#   4. Keep any existing companycam URL on a ticket when replacing the list.
#      Add or update companycam only for a confident CompanyCam match of
#      customer name AND street address (https://app.companycam.com/projects/<id>).
#      Leave it off if there is no confident match; do not guess.
python3 build_base_tickets.py
# Do not use --no-fsm on the weekday refresh: open WO appointments fill appointment
# and the schedule object (date, tech, window). --no-fsm is only for a geocode-only run.
# Confirm geocode_failures is [] (or report unmapped keys; never invent coordinates).
# Spot-check schedule.scheduled / schedule.label for tickets that are actually booked.
git add base_tickets_input.json base_tickets.json base_geocache.json
git status   # should not stage index.html, projects.json, or build_data.py
git commit -m "BASE tickets refresh YYYY-MM-DD HH:MM MST"
git push origin main
```

`FSM_CLI` defaults to `/workspace/zoho-fsm-mcp/fsm.py` (override with the env var if needed). No secrets belong in this repo.

### `base_tickets_input.json` schema
```json
{
  "as_of": "YYYY-MM-DD",
  "tickets": [
    {
      "key": "deps-md1",
      "customer": "Roger De Moor",
      "address": "6228 Brisa Del Mar Dr, El Paso, TX",
      "title": "PM to INV Communication Failure (PM Error 411.0)",
      "priority": "High",
      "due": "2026-12-07",
      "svc_job": "26001225SVC",
      "wo": "26WO-2778",
      "companycam": "https://app.companycam.com/projects/112948612"
    }
  ]
}
```
Field notes:
- `as_of`: date the Created and Scheduled lists were read (America/Denver).
- `key`: BOS ticket key (used to build the BOS URL). Required.
- `customer`: first and last name (string). Required.
- `address`: street, city, state (append `, El Paso, TX` when the source has only a street). Required for a pin.
- `title`: BOS ticket title.
- `priority`: `High`, `Medium`, or `Low`.
- `due`: `YYYY-MM-DD`.
- `state`: `Created` or `Scheduled`.
- `scheduled_for`: `YYYY-MM-DD` when the ticket is Scheduled in BOS; omit otherwise. Update this when BOS reschedules. Do not append ` (Scheduled Mon D)` to `title` (the popup Schedule line covers it; the page also strips a leftover suffix).
- `schedule_sync` (optional): the Schedule Sync cell from the Job Numbers BASE Service tab, copied by Key. Used only as fallback when `state` is not Scheduled and FSM has no open appointment.
- `svc_job`: Job Numbers SVC Job # (e.g. `26001225SVC`).
- `wo`: FSM work order number (e.g. `26WO-2778`).
- `companycam` (optional): `https://app.companycam.com/projects/<id>` for a confident name-and-street CompanyCam match. Omit when there is no confident match. The build script copies a valid URL through to `base_tickets.json` and otherwise sets it to null, so a morning refresh keeps existing links.
- `_comment` is optional and ignored by the script.

`build_base_tickets.py` writes `base_tickets.json` as `{generated, as_of, tickets, geocode_failures}`. Each ticket also has `lat`, `lng`, `geocode`, `matched_address`, `appointment` (raw FSM appointment text, or null), `schedule` (`scheduled` boolean, `date`, `date_label`, `tech`, `window`, `label`, `source` of `fsm` / `bos` / `sheet` / null), `fsm` (FSM WO URL), `bos` (BOS ticket URL), and `companycam` (CompanyCam project URL, or null). A ticket is scheduled if BOS `state` is Scheduled, else if FSM has an open (not completed/cancelled) appointment, else if `schedule_sync` starts with "Scheduled". Display details prefer the FSM appointment when one exists, because it includes tech and window and stays current if BOS `scheduled_for` is stale.

## Privacy
This site is PUBLIC. It intentionally includes customer addresses and phone numbers (approved by Luke). Anyone with the link can see them.
