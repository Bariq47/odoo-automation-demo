# Repository Notes

## Layout and wiring
- Repo root is `odoo-automation-demo/`; the only app code is the Odoo 19 addon `odoo/addons/custom/ai_automation`.
- The addon is controllers-only: `api.py`, `inventory.py`, `stock_operations.py`. `models/` is empty and `__manifest__.py` has `data: []`.
- Register any new controller module in `odoo/addons/custom/ai_automation/controllers/__init__.py`, otherwise its routes never load.
- `docker-compose.yml` mounts `./odoo/config` to `/etc/odoo` and `./odoo/addons/custom` to `/mnt/extra-addons`; `odoo.conf` sets `addons_path` to include `/mnt/extra-addons`.

## Run and verify
- Start the stack with `docker compose up -d`; UI/API is on `http://localhost:8069`. Odoo runs `odoo -c /etc/odoo/odoo.conf` with no dev autoreload, so restart with `docker compose restart odoo` after Python edits.
- Manifest/model/schema changes need an addon upgrade (`-u ai_automation` in the container or Apps UI), not just a restart.
- There is no test, lint, formatter, or typecheck config in this repo. Verify with `curl` against `/api/hermes/*` plus `docker compose logs --tail=200 odoo`.
- Credentials are duplicated and currently disagree across `.env`, `docker-compose.yml`, and `odoo/config/odoo.conf`. Change all three together; `.env` is gitignored, so never commit it.

## API conventions
- All `/api/hermes/*` routes except `GET /api/hermes/health` use Odoo `auth='bearer'` and `csrf=False`. There is no custom token code in the addon: send an Odoo user API key as `Authorization: Bearer <key>`.
- Responses are JSON via `request.make_json_response`. `stock_operations.py` uses `_error(message, status)` / `_response(data, status)` helpers.
- Records are scoped to `request.env.company`; test data must belong to that company.
- JSON bodies are read with `request.httprequest.get_json(silent=True)`; invalid/non-object bodies become `{}`. `_to_int` requires a positive integer; `_to_quantity` requires a finite number > 0.
- Pagination differs by file: `stock_operations.py` clamps `limit` to 1–100, `inventory.py` to 1–200.
- Receipt, delivery, and internal-transfer creation all funnel through `_create_picking()`: it selects a company/warehouse-specific `stock.picking.type` by code, validates location usage (`supplier`/`internal`/`customer`), rejects non-storable products, then creates and confirms the picking. Only `outgoing` and `internal` call `action_assign()`.

## Endpoint gotchas
- `POST /api/hermes/stock-pickings/<id>/validate` expects `moves: [{move_id, quantity, lot_id?|lot_name?}]`. `move_id` is a `stock.move` ID from the picking response, not the picking ID. Use either `lot_id` or `lot_name`, never both; serial-tracked products require quantity 1. It can return HTTP 409 with `validation_action` when Odoo needs a wizard.
- `POST /api/hermes/stock-scraps` requires `scrap_location_id` whose location `usage` is `inventory` (e.g. `WH/Scrap`), checks `available_quantity`, then calls `scrap.action_validate()`.
- `GET /api/hermes/stock-adjustments` reads `stock.move` with `is_inventory=True`; it returns 501 if that field is absent in the running Odoo version.
- Assign/validate/cancel look up pickings by ID **and** current company; an ID from another company returns 404.
- On Odoo 19, `stock.move` has no `name` field; use `description_picking` or omit it when building `move_ids` commands. Passing `name` raises `ValueError` and previously surfaced as a generic 500.

## Source reliability
- `odoo_hermes_current_context.md` is an untracked hand-written debugging log. Its status tables (e.g. "create → 500") can be stale; trust current controller code and live Odoo logs over it.
