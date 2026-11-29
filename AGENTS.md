# Repository Notes

## Layout and wiring
- Repo root is `odoo-automation-demo/`; only app code is the Odoo 19 addon `odoo/addons/custom/ai_automation`.
- Addon is controllers-only (`api.py`, `inventory.py`, `stock_operations.py`); `models/` is empty and manifest `data: []`.
- Register new controller modules in `odoo/addons/custom/ai_automation/controllers/__init__.py` or routes never load.
- `docker-compose.yml` mounts `./odoo/config` to `/etc/odoo` and `./odoo/addons/custom` to `/mnt/extra-addons`; `odoo.conf` adds `/mnt/extra-addons` to `addons_path`.

## Run and verify
- `docker compose up -d`; UI/API is at `http://localhost:8069`. Odoo command has no dev autoreload: restart with `docker compose restart odoo` after Python edits.
- Manifest/model/schema changes need an addon upgrade (`-u ai_automation` or Apps UI), not just a restart.
- No test/lint/formatter/typecheck config. `test_hermes_api.sh` is the plain-curl smoke script; set `ODOO_URL` and `ODOO_API_KEY` (an Odoo user API key; not in `.env`) first, and watch `docker logs -f --since 10m odoo`.
- Take picking/move IDs from each create response; never reuse IDs from earlier runs.
- DB password is duplicated but inconsistent: `docker-compose.yml` `POSTGRES_PASSWORD` differs from `odoo.conf` `db_password`; `.env` has its own copies. Change all together; `.env` is gitignored.

## API conventions
- All `/api/hermes/*` routes except `GET /api/hermes/health` use `auth='bearer'` and `csrf=False`; send `Authorization: Bearer <Odoo user API key>`. There is no custom token code.
- Responses are JSON via `request.make_json_response`; `stock_operations.py` uses `_error()` / `_response()`.
- Stock Operations routes filter by `request.env.company`; test data must belong to that company.
- JSON bodies use `request.httprequest.get_json(silent=True)`; invalid/non-object bodies become `{}`. `_to_int` needs a positive integer; `_to_quantity` needs a finite number > 0.
- Pagination differs by file: `stock_operations.py` clamps `limit` to 1–100; `inventory.py` to 1–200.
- Receipt/delivery/transfer creation all use `_create_picking()`: company/warehouse-specific picking type by code, location usage checks, storable products only, then confirm; only `outgoing` and `internal` call `action_assign()`.

## Endpoint gotchas
- `POST /api/hermes/stock-pickings/<id>/validate` expects `moves: [{move_id, quantity, lot_id?|lot_name?}]`; `move_id` is a `stock.move` ID from the picking response, not the picking ID. Never pass both lot fields; serial products need quantity 1. A wizard need returns HTTP 409 with `validation_action`.
- `POST /api/hermes/stock-scraps` requires `scrap_location_id` whose location `usage` is `inventory` (e.g. `WH/Scrap`), checks `available_quantity`, then calls `scrap.action_validate()`.
- `GET /api/hermes/stock-adjustments` reads `stock.move` with `is_inventory=True`; returns 501 if that field is absent.
- Assign/validate/cancel look up pickings by ID **and** current company; other companies' IDs return 404.
- Do not add `name` to `move_ids` values on Odoo 19; current code omits it and prior use caused generic 500s.

## Source reliability
- `odoo_hermes_current_context.md` is an untracked debugging log; its status tables (e.g. "create → 500") are stale. Trust controller code and live Odoo logs.
