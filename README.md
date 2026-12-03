# SSL open Zoho Projects map
Static site: `index.html` loads `projects.json` (re-checked every 30 min, cache-busted).
Live refresh: regenerate `projects.json` from Zoho Projects (get_projects_list, portal 699799171) + CompanyCam (list_projects) with `build_data.py <zoho_list_dump>` and push; the page picks up the new file on its next refresh. No credentials live in this repo.

## Refresh
Run `python3 build_data.py` (needs Zoho/CompanyCam access on the box; no secrets are stored in this repo), then commit and push the updated `projects.json`. Pages redeploys automatically.

## BASE Service layer (Base Power BOS tickets)
Separate from the Zoho Projects data so a `build_data.py` refresh never touches it.
- `base_tickets_input.json` — the open BOS tickets. Replace it from the BOS *Created* and *Scheduled* lists + 2026 Job Numbers BASE Service tab. `customer` must be first and last name; prefer the FSM work-order contact if the sheet is abbreviated or disagrees (e.g. sheet "DevMoor" vs FSM "Roger De Moor"). Optional `companycam` is an `https://app.companycam.com/projects/<id>` URL; keep it when refreshing the list, and only add or change it on a confident CompanyCam match of customer name **and** street address (skip if unsure).
- `python3 build_base_tickets.py` — geocodes (US Census, Nominatim fallback; cached in `base_geocache.json`; pins must land in the El Paso box or are left unmapped and listed in `geocode_failures`), does a read-only FSM lookup for each WO's open appointment (`--no-fsm` to skip), writes `bos` as `https://bos.basepowercompany.com/org/external/app/ssl/tickets/<key>`, carries `companycam` through from the input when it is a valid CompanyCam project URL, and writes `base_tickets.json`. The page also builds that BOS URL from the key if `bos` is missing.
- `index.html` loads `base_tickets.json` next to `projects.json`; it adds the **BASE (n)** chip to *Work type* (teal hexagon pins, red ring = overdue). BASE counts in **All** but not in EE/HVAC/Both/EV. Each popup has a **BOS ticket** link (new tab) plus **FSM WO** and **Directions**; a **CompanyCam** button appears only when `companycam` is set. The key in the side list is the same BOS link.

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
#   2. 2026 Job Numbers, BASE Service tab (SVC Job #, WO, customer)
#   3. Full customer first+last name from FSM, read-only:
#        python3 /workspace/zoho-fsm-mcp/fsm.py wo-get <WO> --no-transitions
#      Use the `customer` field on the work order. Prefer FSM if the sheet disagrees.
#      If a first name cannot be found, leave the surname and report it. Do not guess.
#   4. Keep any existing companycam URL on a ticket when replacing the list.
#      Add or update companycam only for a confident CompanyCam match of
#      customer name AND street address (https://app.companycam.com/projects/<id>).
#      Leave it off if there is no confident match; do not guess.
python3 build_base_tickets.py
# Optional: python3 build_base_tickets.py --no-fsm   # skip appointment/FSM lookup
# Confirm geocode_failures is [] (or report unmapped keys; never invent coordinates).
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
- `scheduled_for`: `YYYY-MM-DD` when the ticket is Scheduled; omit otherwise. The popup has no state field, so append ` (Scheduled Mon D)` to `title` for scheduled tickets so it shows on the pin.
- `svc_job`: Job Numbers SVC Job # (e.g. `26001225SVC`).
- `wo`: FSM work order number (e.g. `26WO-2778`).
- `companycam` (optional): `https://app.companycam.com/projects/<id>` for a confident name-and-street CompanyCam match. Omit when there is no confident match. The build script copies a valid URL through to `base_tickets.json` and otherwise sets it to null, so a morning refresh keeps existing links.
- `_comment` is optional and ignored by the script.

`build_base_tickets.py` writes `base_tickets.json` as `{generated, as_of, tickets, geocode_failures}`. Each ticket also has `lat`, `lng`, `geocode`, `matched_address`, `appointment` (or null → "unscheduled" on the page), `fsm` (FSM WO URL), `bos` (BOS ticket URL), and `companycam` (CompanyCam project URL, or null).

## Privacy
This site is PUBLIC. It intentionally includes customer addresses and phone numbers (approved by Luke). Anyone with the link can see them.
