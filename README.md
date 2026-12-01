# SSL open Zoho Projects map
Static site: `index.html` loads `projects.json` (re-checked every 30 min, cache-busted).
Live refresh: regenerate `projects.json` from Zoho Projects (get_projects_list, portal 699799171) + CompanyCam (list_projects) with `build_data.py <zoho_list_dump>` and push; the page picks up the new file on its next refresh. No credentials live in this repo.

## Refresh
Run `python3 build_data.py` (needs Zoho/CompanyCam access on the box; no secrets are stored in this repo), then commit and push the updated `projects.json`. Pages redeploys automatically.

## BASE Service layer (Base Power BOS tickets)
Separate from the Zoho Projects data so a `build_data.py` refresh never touches it.
- `base_tickets_input.json` — the open BOS tickets (key, customer, address, title, priority, due, SVC Job #, WO). Replace it from the BOS *Created* list + Job Numbers sheet.
- `python3 build_base_tickets.py` — geocodes (US Census, Nominatim fallback; cached in `base_geocache.json`; pins must land in the El Paso box or are left unmapped and listed in `geocode_failures`), does a read-only FSM lookup for each WO's open appointment (`--no-fsm` to skip), and writes `base_tickets.json`.
- `index.html` loads `base_tickets.json` next to `projects.json`; it adds the **BASE (n)** chip to *Work type* (teal hexagon pins, red ring = overdue). BASE counts in **All** but not in EE/HVAC/Both/EV.
Refresh: run `build_base_tickets.py`, commit `base_tickets_input.json`, `base_tickets.json`, `base_geocache.json`.

## Privacy
This site is PUBLIC. It intentionally includes customer addresses and phone numbers (approved by Luke). Anyone with the link can see them.
