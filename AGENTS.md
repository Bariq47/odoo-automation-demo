# Repository Notes

## Layout and wiring
- Repo root holds only infra/docs plus the Odoo 19 addon `odoo/addons/custom/ai_automation`; no README, root test/lint/typecheck config, or CI.
- Addon is controllers-only (`controllers/{api,inventory,stock_operations,purchase}.py`); `models/` is empty and manifest `data: []`.
- Register new controller modules in `controllers/__init__.py` or routes never load. Manifest/model/schema changes need addon upgrade (`-u ai_automation` or Apps UI), not just restart.
- `docker-compose.yml` mounts `./odoo/config:/etc/odoo` and `./odoo/addons/custom:/mnt/extra-addons`; `odoo.conf` adds `/mnt/extra-addons` to `addons_path`.

## Run and verify
- `docker compose up -d`; Odoo UI/API at `http://localhost:8069`. No dev autoreload: `docker compose restart odoo` after Python edits.
- Smoke script: `test_hermes_api.sh` (gitignored, local). Set `ODOO_URL` and `ODOO_API_KEY` (Odoo user API key, not in `.env`); run `bash test_hermes_api.sh` or copy individual curl commands. Watch logs: `docker logs -f --since 10m odoo`.
- DB password is inconsistent/duplicated across `docker-compose.yml` (`POSTGRES_PASSWORD`), `odoo/config/odoo.conf` (`db_password`), and `.env`; change all together. `.env` is tracked by git despite being gitignored - avoid committing secret changes.

## API conventions
- All routes are HTTP+JSON under `/api/hermes/*`, `csrf=False`, `auth='bearer'` (Odoo user API key, `Authorization: Bearer ...`); `GET /api/hermes/health` is the only `auth='public'` route. Keep `purchase.py` on bearer too - switching it to `auth='none'` empties `request.env.company` (breaks company scoping and `company.currency_id`).
- Response styles differ: `stock_operations.py`/`purchase.py` use `_response()`/`_error()` and include `success`; `api.py`/`inventory.py` return `request.make_json_response(...)` directly. Preserve the local module's pattern.
- JSON bodies: `stock_operations.py` uses `request.httprequest.get_json(silent=True)` (invalid/non-object -> `{}`); `purchase.py` uses `request.get_json_data() or {}`. Query params use `request.params` or `request.httprequest.args` depending on module.
- Company scoping is common (`request.env.company` / explicit `company_id` domain), especially in stock/purchase operations; test data must belong to the active company. Stock operation lookups by ID also filter company - other companies' IDs return 404.
- Validation differs by module: `stock_operations.py` has `_to_int` (positive int), `_to_quantity` (finite > 0), pagination clamp 1-100; `inventory.py` clamps limit 1-200 but parses ints directly; `purchase.py` has its own checks and Indonesian error strings.
- Purchase currency: default is `company.currency_id`; payload `currency_id` overrides it. Resolve currencies with `active_test=False` (company currencies can be inactive). If server returns "Currency tidak ditemukan" on default payload, ensure latest `purchase.py` is deployed and Odoo restarted.

## Endpoint gotchas
- Stock create flows (`_create_picking`) require company/warehouse picking type, location usage checks, storable products; confirm after create; only `outgoing`/`internal` call `action_assign()`.
- `POST /api/hermes/stock-pickings/<id>/validate` expects `moves: [{move_id, quantity, lot_id?|lot_name?}]`; `move_id` is a `stock.move` ID from picking response. Never pass both lot fields; serial products need quantity 1. Wizard responses return HTTP 409 with `validation_action`.
- `POST /api/hermes/stock-scraps` needs `scrap_location_id` with `usage='inventory'`, checks `available_quantity`, then `action_validate()`.
- `GET /api/hermes/stock-adjustments` returns 501 if `stock.move.is_inventory` is absent.
- Do not add `name` to `move_ids` values on Odoo 19; prior use caused generic 500s.
- Odoo 19 field renames vs older versions: `purchase.order.note` (not `notes`); `purchase.order.line.product_uom_id` (not `product_uom`); `purchase.order.line.tax_ids` (not `taxes_id`). `purchase.py` still accepts payload key `notes` but maps it to `note`. Guard optional fields like `receipt_status` with `'<field>' in purchase._fields`.
- `odoo_hermes_current_context.md` contains debugging logs - trust controller code and live Odoo logs.