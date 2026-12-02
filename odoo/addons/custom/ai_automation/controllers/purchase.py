
import logging
import math

from odoo import http
from odoo.http import request


_logger = logging.getLogger(__name__)


class HermesPurchaseController(http.Controller):

    # ---------------------------------------------------------
    # COMMON RESPONSE
    # ---------------------------------------------------------

    def _response(self, data, status=200):
        return request.make_json_response(data, status=status)

    def _error(self, message, status=400):
        return self._response({
            "success": False,
            "error": message,
        }, status)

    def _get_payload(self):
        return request.get_json_data() or {}

    def _get_company(self):
        return request.env.company

    # ---------------------------------------------------------
    # PURCHASE SERIALIZER
    # ---------------------------------------------------------

    def _get_purchase_data(self, purchase):
        return {
            "id": purchase.id,
            "name": purchase.name,
            "state": purchase.state,

            "vendor": {
                "id": purchase.partner_id.id,
                "name": purchase.partner_id.name,
            } if purchase.partner_id else False,

            "date_order": str(purchase.date_order) if purchase.date_order else False,

            "currency": {
                "id": purchase.currency_id.id,
                "name": purchase.currency_id.name,
                "symbol": purchase.currency_id.symbol,
            } if purchase.currency_id else False,

            "amount_untaxed": purchase.amount_untaxed,
            "amount_tax": purchase.amount_tax,
            "amount_total": purchase.amount_total,

            "notes": purchase.note or False,

            "receipt_status": (
                purchase.receipt_status
                if "receipt_status" in purchase._fields
                else False
            ),

            "receipts": [
                {
                    "id": picking.id,
                    "name": picking.name,
                    "state": picking.state,
                    "scheduled_date": (
                        str(picking.scheduled_date)
                        if picking.scheduled_date else False
                    ),
                }
                for picking in purchase.picking_ids
            ],

            "lines": [
                {
                    "id": line.id,
                    "product_id": line.product_id.id,
                    "product_name": line.product_id.display_name,
                    "description": line.name,
                    "quantity": line.product_qty,
                    "received_quantity": line.qty_received,
                    "invoiced_quantity": line.qty_invoiced,
                    "uom": line.product_uom_id.name,
                    "price_unit": line.price_unit,
                    "subtotal": line.price_subtotal,
                    "total": line.price_total,

                    "taxes": [
                        {
                            "id": tax.id,
                            "name": tax.name,
                        }
                        for tax in line.tax_ids
                    ],

                    "date_planned": (
                        str(line.date_planned)
                        if line.date_planned else False
                    ),
                }
                for line in purchase.order_line
                if not line.display_type
            ],

            "company": {
                "id": purchase.company_id.id,
                "name": purchase.company_id.name,
            },
        }

    # ---------------------------------------------------------
    # CREATE PURCHASE / RFQ
    # POST /api/hermes/purchases
    # ---------------------------------------------------------

    @http.route(
        "/api/hermes/purchases",
        type="http",
        auth="bearer",
        methods=["POST"],
        csrf=False,
    )
    def create_purchase(self, **kwargs):

        try:
            payload = self._get_payload()
            company = self._get_company()

            partner_id = payload.get("partner_id")
            lines = payload.get("lines")

            if not partner_id:
                return self._error("partner_id wajib diisi")

            if not isinstance(lines, list) or not lines:
                return self._error("Minimal harus ada satu purchase line")

            try:
                partner_id = int(partner_id)
            except (TypeError, ValueError):
                return self._error("partner_id harus berupa integer")

            Partner = request.env["res.partner"].sudo()

            vendor = Partner.search([
                ("id", "=", partner_id),
                ("supplier_rank", ">", 0),
                "|",
                ("company_id", "=", False),
                ("company_id", "=", company.id),
            ], limit=1)

            if not vendor:
                return self._error(
                    "Vendor tidak ditemukan atau bukan supplier"
                , 404)

            Product = request.env["product.product"].sudo()
            OrderLine = request.env["purchase.order.line"].sudo()

            order_lines = []

            for index, item in enumerate(lines, start=1):

                if not isinstance(item, dict):
                    return self._error(
                        f"Line ke-{index} harus berupa object"
                    )

                product_id = item.get("product_id")
                quantity = item.get("quantity")
                price_unit = item.get("price_unit")

                if not product_id or quantity is None or price_unit is None:
                    return self._error(
                        f"Line ke-{index}: product_id, quantity, "
                        "dan price_unit wajib diisi"
                    )

                try:
                    product_id = int(product_id)
                    quantity = float(quantity)
                    price_unit = float(price_unit)
                except (TypeError, ValueError):
                    return self._error(
                        f"Line ke-{index}: nilai ID, quantity, "
                        "atau price_unit tidak valid"
                    )

                if not math.isfinite(quantity) or quantity <= 0:
                    return self._error(
                        f"Line ke-{index}: quantity harus lebih dari 0"
                    )

                if not math.isfinite(price_unit) or price_unit < 0:
                    return self._error(
                        f"Line ke-{index}: price_unit tidak boleh negatif"
                    )

                product = Product.search([
                    ("id", "=", product_id),
                    ("purchase_ok", "=", True),
                    "|",
                    ("company_id", "=", False),
                    ("company_id", "=", company.id),
                ], limit=1)

                if not product:
                    return self._error(
                        f"Product ID {product_id} tidak ditemukan "
                        "atau tidak dapat dibeli",
                        404,
                    )

                default_uom = (
                    product.uom_po_id
                    if "uom_po_id" in product._fields
                    else product.uom_id
                )
                uom_id = item.get("uom_id")
                if uom_id:
                    try:
                        uom = request.env["uom.uom"].sudo().browse(
                            int(uom_id)
                        ).exists()
                    except (TypeError, ValueError):
                        return self._error(
                            f"Line ke-{index}: uom_id tidak valid"
                        )
                else:
                    uom = default_uom

                if not uom:
                    return self._error(
                        f"Line ke-{index}: UoM produk tidak ditemukan"
                    )

                if hasattr(uom, "_has_common_reference"):
                    compatible = uom._has_common_reference(default_uom)
                elif "category_id" in uom._fields and "category_id" in default_uom._fields:
                    compatible = uom.category_id == default_uom.category_id
                else:
                    compatible = uom == default_uom

                if not compatible:
                    return self._error(
                        f"UoM pada line ke-{index} tidak sesuai "
                        "dengan kategori satuan produk"
                    )

                line_values = {
                    "product_id": product.id,
                    "name": item.get("description") or product.display_name,
                    "product_qty": quantity,
                    "product_uom_id": uom.id,
                    "price_unit": price_unit,
                }

                if item.get("date_planned"):
                    line_values["date_planned"] = item["date_planned"]

                order_lines.append((0, 0, line_values))

            currency_id = payload.get("currency_id")
            if currency_id:
                try:
                    currency_id = int(currency_id)
                except (TypeError, ValueError):
                    return self._error("currency_id harus berupa integer")

                currency = (
                    request.env["res.currency"]
                    .sudo()
                    .with_context(active_test=False)
                    .browse(currency_id)
                    .exists()
                )
                if not currency:
                    return self._error("Currency tidak ditemukan", 404)
            else:
                currency = company.currency_id
                if not currency:
                    return self._error("Currency company tidak ditemukan", 404)

            purchase_values = {
                "partner_id": vendor.id,
                "company_id": company.id,
                "currency_id": currency.id,
                "order_line": order_lines,
            }

            if payload.get("date_order"):
                purchase_values["date_order"] = payload["date_order"]

            if payload.get("notes"):
                purchase_values["note"] = payload["notes"]

            purchase = request.env["purchase.order"].sudo().create(
                purchase_values
            )

            return self._response({
                "success": True,
                "message": "Request for Quotation berhasil dibuat",
                "data": self._get_purchase_data(purchase),
            }, 201)

        except Exception as e:
            _logger.exception("Error creating purchase order")
            return self._error(str(e), 500)

    # ---------------------------------------------------------
    # LIST PURCHASE
    # GET /api/hermes/purchases
    # ---------------------------------------------------------

    @http.route(
        "/api/hermes/purchases",
        type="http",
        auth="bearer",
        methods=["GET"],
        csrf=False,
    )
    def list_purchases(self, **kwargs):

        try:
            Purchase = request.env["purchase.order"].sudo()
            company = self._get_company()

            domain = [
                ("company_id", "=", company.id),
            ]

            state = request.params.get("state")
            vendor_id = request.params.get("vendor_id")
            search = request.params.get("search")
            date_from = request.params.get("date_from")
            date_to = request.params.get("date_to")

            allowed_states = [
                "draft",
                "sent",
                "to approve",
                "purchase",
                "done",
                "cancel",
            ]

            if state:
                if state not in allowed_states:
                    return self._error("State purchase tidak valid")

                domain.append(("state", "=", state))

            if vendor_id:
                domain.append(("partner_id", "=", int(vendor_id)))

            if search:
                domain += [
                    "|",
                    ("name", "ilike", search),
                    ("partner_id.name", "ilike", search),
                ]

            if date_from:
                domain.append(("date_order", ">=", date_from))

            if date_to:
                domain.append(("date_order", "<=", date_to + " 23:59:59"))

            limit = min(int(request.params.get("limit", 20)), 100)
            offset = max(int(request.params.get("offset", 0)), 0)

            total = Purchase.search_count(domain)

            purchases = Purchase.search(
                domain,
                order="create_date desc, id desc",
                limit=limit,
                offset=offset,
            )

            return self._response({
                "success": True,
                "total": total,
                "limit": limit,
                "offset": offset,
                "data": [
                    self._get_purchase_data(purchase)
                    for purchase in purchases
                ],
            })

        except Exception as e:
            _logger.exception("Error listing purchases")
            return self._error(str(e), 500)

    # ---------------------------------------------------------
    # PURCHASE DETAIL
    # GET /api/hermes/purchases/<id>
    # ---------------------------------------------------------

    @http.route(
        "/api/hermes/purchases/<int:purchase_id>",
        type="http",
        auth="bearer",
        methods=["GET"],
        csrf=False,
    )
    def get_purchase(self, purchase_id, **kwargs):

        try:
            purchase = request.env["purchase.order"].sudo().search([
                ("id", "=", purchase_id),
                ("company_id", "=", self._get_company().id),
            ], limit=1)

            if not purchase:
                return self._error("Purchase order tidak ditemukan", 404)

            return self._response({
                "success": True,
                "data": self._get_purchase_data(purchase),
            })

        except Exception as e:
            _logger.exception("Error getting purchase detail")
            return self._error(str(e), 500)
