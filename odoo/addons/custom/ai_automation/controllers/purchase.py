
import logging
import math

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)

    
class hermesPurchaseController(http.Controller):    
    # ==========================================================
    # PURCHASE HELPERS
    # ==========================================================

    def _get_purchase_data(self, purchase):
        return {
            "id": purchase.id,
            "name": purchase.name,
            "state": purchase.state,

            "vendor": {
                "id": purchase.partner_id.id,
                "name": purchase.partner_id.name,
            } if purchase.partner_id else False,

            "date_order": (
                str(purchase.date_order)
                if purchase.date_order else False
            ),

            "currency": {
                "id": purchase.currency_id.id,
                "name": purchase.currency_id.name,
                "symbol": purchase.currency_id.symbol,
            } if purchase.currency_id else False,

            "amount_untaxed": purchase.amount_untaxed,
            "amount_tax": purchase.amount_tax,
            "amount_total": purchase.amount_total,

            "notes": purchase.notes or False,

            "receipt_status": (
                purchase.receipt_status
                if 'receipt_status' in purchase._fields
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
                    "uom": line.product_uom.name,
                    "price_unit": line.price_unit,
                    "subtotal": line.price_subtotal,
                    "total": line.price_total,
                    "taxes": [
                        {
                            "id": tax.id,
                            "name": tax.name,
                        }
                        for tax in line.taxes_id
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

    # ==========================================================
    # CREATE PURCHASE / RFQ
    # ==========================================================

    @http.route(
        '/api/hermes/purchases',
        type='http',
        auth='bearer',
        methods=['POST'],
        csrf=False
    )
    def create_purchase(self, **kwargs):
        try:
            payload = self._get_payload()

            company = request.env.company

            Purchase = request.env['purchase.order']
            Partner = request.env['res.partner']
            Product = request.env['product.product']

            # --------------------------------------------------
            # 1. Validate vendor
            # --------------------------------------------------

            vendor_id = payload.get('partner_id')

            if not vendor_id:
                return self._error('partner_id is required')

            try:
                vendor_id = int(vendor_id)
            except (ValueError, TypeError):
                return self._error('Invalid partner_id')

            vendor = Partner.search([
                ('id', '=', vendor_id),
                ('supplier_rank', '>', 0),
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id),
            ], limit=1)

            if not vendor:
                return self._error(
                    'Vendor not found or partner is not a supplier',
                    404
                )

            # --------------------------------------------------
            # 2. Validate purchase lines
            # --------------------------------------------------

            lines = payload.get('lines')

            if not isinstance(lines, list) or not lines:
                return self._error(
                    'lines must be a non-empty array'
                )

            line_commands = []

            for index, line in enumerate(lines):

                if not isinstance(line, dict):
                    return self._error(
                        'Invalid line at index %s' % index
                    )

                product_id = line.get('product_id')
                quantity = line.get('quantity')
                price_unit = line.get('price_unit')

                if not product_id:
                    return self._error(
                        'product_id is required at line %s' % index
                    )

                if quantity is None or price_unit is None:
                    return self._error(
                        'quantity and price_unit are required '
                        'at line %s' % index
                    )

                try:
                    product_id = int(product_id)
                    quantity = float(quantity)
                    price_unit = float(price_unit)
                except (ValueError, TypeError):
                    return self._error(
                        'Invalid product_id, quantity or price_unit '
                        'at line %s' % index
                    )

                if (
                    not math.isfinite(quantity)
                    or not math.isfinite(price_unit)
                ):
                    return self._error(
                        'Quantity and price must be finite numbers'
                    )

                if quantity <= 0:
                    return self._error(
                        'Quantity must be greater than zero'
                    )

                if price_unit < 0:
                    return self._error(
                        'Price cannot be negative'
                    )

                product = Product.search([
                    ('id', '=', product_id),
                    ('purchase_ok', '=', True),
                    '|',
                    ('company_id', '=', False),
                    ('company_id', '=', company.id),
                ], limit=1)

                if not product:
                    return self._error(
                        'Purchasable product %s not found'
                        % product_id,
                        404
                    )

                # Use the product's Purchase UoM.
                purchase_uom = product.uom_po_id

                if not purchase_uom:
                    purchase_uom = product.uom_id

                # Optional UoM override.
                uom_id = line.get('uom_id')

                if uom_id:
                    try:
                        uom_id = int(uom_id)
                    except (ValueError, TypeError):
                        return self._error('Invalid uom_id')

                    uom = request.env['uom.uom'].browse(
                        uom_id
                    ).exists()

                    if not uom:
                        return self._error(
                            'UoM not found: %s' % uom_id,
                            404
                        )

                    if uom.category_id != purchase_uom.category_id:
                        return self._error(
                            'UoM category does not match product'
                        )

                    purchase_uom = uom

                line_values = {
                    'product_id': product.id,
                    'name': line.get(
                        'description',
                        product.display_name
                    ),
                    'product_qty': quantity,
                    'product_uom': purchase_uom.id,
                    'price_unit': price_unit,
                }

                # Optional expected delivery per line.
                expected_date = line.get('date_planned')

                if expected_date:
                    line_values['date_planned'] = expected_date

                line_commands.append(
                    (0, 0, line_values)
                )

            # --------------------------------------------------
            # 3. Validate currency
            # --------------------------------------------------

            currency_id = payload.get('currency_id')

            if currency_id:
                try:
                    currency_id = int(currency_id)
                except (ValueError, TypeError):
                    return self._error('Invalid currency_id')

                currency = request.env['res.currency'].search([
                    ('id', '=', currency_id),
                    ('active', '=', True),
                ], limit=1)

                if not currency:
                    return self._error(
                        'Currency not found or inactive',
                        404
                    )
            else:
                currency = company.currency_id

            # --------------------------------------------------
            # 4. Create Purchase Order
            # --------------------------------------------------

            purchase_values = {
                'partner_id': vendor.id,
                'company_id': company.id,
                'currency_id': currency.id,
                'order_line': line_commands,
            }

            if payload.get('date_order'):
                purchase_values['date_order'] = (
                    payload['date_order']
                )

            if payload.get('notes'):
                purchase_values['notes'] = payload['notes']

            purchase = Purchase.create(purchase_values)

            return self._response({
                "success": True,
                "message": "Request for Quotation created",
                "data": self._get_purchase_data(purchase),
            }, 201)

        except Exception as e:
            import logging
            logging.getLogger(__name__).exception(
                "Failed to create purchase"
            )
            return self._error(str(e), 500)

    # ==========================================================
    # GET PURCHASE LIST
    # ==========================================================

    @http.route(
        '/api/hermes/purchases',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_purchases(self, **kwargs):
        try:
            Purchase = request.env['purchase.order']

            domain = [
                ('company_id', '=', request.env.company.id)
            ]

            # Filter by state.
            state = request.params.get('state')

            allowed_states = [
                'draft',
                'sent',
                'to approve',
                'purchase',
                'done',
                'cancel',
            ]

            if state:
                if state not in allowed_states:
                    return self._error(
                        'Invalid purchase state',
                        400
                    )

                domain.append(('state', '=', state))

            # Filter by vendor.
            vendor_id = request.params.get('vendor_id')

            if vendor_id:
                try:
                    vendor_id = int(vendor_id)
                except (ValueError, TypeError):
                    return self._error('Invalid vendor_id')

                domain.append(
                    ('partner_id', '=', vendor_id)
                )

            # Search by PO name or vendor name.
            search = request.params.get('search')

            if search:
                domain += [
                    '|',
                    ('name', 'ilike', search),
                    ('partner_id.name', 'ilike', search),
                ]

            # Date filters.
            date_from = request.params.get('date_from')
            date_to = request.params.get('date_to')

            if date_from:
                domain.append(
                    ('date_order', '>=', date_from)
                )

            if date_to:
                domain.append(
                    ('date_order', '<=', date_to + ' 23:59:59')
                )

            limit = min(
                max(int(request.params.get('limit', 50)), 1),
                100
            )

            offset = max(
                int(request.params.get('offset', 0)),
                0
            )

            total = Purchase.search_count(domain)

            purchases = Purchase.search(
                domain,
                limit=limit,
                offset=offset,
                order='create_date desc, id desc'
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

        except ValueError as e:
            return self._error(str(e), 400)

        except Exception as e:
            return self._error(str(e), 500)

    # ==========================================================
    # GET PURCHASE DETAIL
    # ==========================================================

    @http.route(
        '/api/hermes/purchases/<int:purchase_id>',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_purchase(self, purchase_id, **kwargs):
        try:
            purchase = request.env['purchase.order'].search([
                ('id', '=', purchase_id),
                ('company_id', '=', request.env.company.id),
            ], limit=1)

            if not purchase:
                return self._error(
                    'Purchase order not found',
                    404
                )

            return self._response({
                "success": True,
                "data": self._get_purchase_data(purchase),
            })

        except Exception as e:
            return self._error(str(e), 500)
