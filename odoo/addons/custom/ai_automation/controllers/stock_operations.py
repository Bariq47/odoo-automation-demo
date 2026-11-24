
import json
import math

from odoo import http
from odoo.http import request


class HermesStockOperationsController(http.Controller):

    # --------------------------------------------------
    # COMMON HELPERS
    # --------------------------------------------------

    def _response(self, data, status=200):
        return request.make_json_response(data, status=status)

    def _error(self, message, status=400):
        return self._response({
            "success": False,
            "error": message
        }, status)

    def _get_payload(self):
        payload = request.httprequest.get_json(silent=True)
        return payload if isinstance(payload, dict) else {}

    def _get_picking_data(self, picking):
        return {
            "id": picking.id,
            "name": picking.name,
            "state": picking.state,
            "picking_type": picking.picking_type_id.name,
            "picking_type_code": picking.picking_type_code,
            "partner": (
                [picking.partner_id.id, picking.partner_id.name]
                if picking.partner_id else False
            ),
            "source_location": [
                picking.location_id.id,
                picking.location_id.complete_name
            ],
            "destination_location": [
                picking.location_dest_id.id,
                picking.location_dest_id.complete_name
            ],
            "scheduled_date": (
                str(picking.scheduled_date)
                if picking.scheduled_date else False
            ),
            "date_done": (
                str(picking.date_done)
                if picking.date_done else False
            ),
            "origin": picking.origin,
            "company": [
                picking.company_id.id,
                picking.company_id.name
            ],
            "moves": [{
                "id": move.id,
                "product_id": move.product_id.id,
                "product_name": move.product_id.display_name,
                "planned_quantity": move.product_uom_qty,
                "processed_quantity": move.quantity,
                "uom": move.product_uom.name,
                "state": move.state,
            } for move in picking.move_ids]
        }

    # --------------------------------------------------
    # GET STOCK PICKINGS
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-pickings',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_stock_pickings(self, **kwargs):
        try:
            Picking = request.env['stock.picking']

            domain = [
                ('company_id', '=', request.env.company.id)
            ]

            picking_type = request.params.get('type')
            state = request.params.get('state')

            if picking_type in ['incoming', 'outgoing', 'internal']:
                domain.append(('picking_type_code', '=', picking_type))

            if state:
                allowed_states = [
                    'draft', 'waiting', 'confirmed',
                    'assigned', 'done', 'cancel'
                ]

                if state not in allowed_states:
                    return self._error('Invalid picking state')

                domain.append(('state', '=', state))

            limit = min(
                max(int(request.params.get('limit', 50)), 1),
                100
            )
            offset = max(int(request.params.get('offset', 0)), 0)

            records = Picking.search(
                domain,
                limit=limit,
                offset=offset,
                order='create_date desc'
            )

            return self._response({
                "success": True,
                "total": len(records),
                "limit": limit,
                "offset": offset,
                "data": [
                    self._get_picking_data(picking)
                    for picking in records
                ]
            })

        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # GET PICKING DETAIL
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-pickings/<int:picking_id>',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_stock_picking(self, picking_id, **kwargs):
        try:
            picking = request.env['stock.picking'].search([
                ('id', '=', picking_id),
                ('company_id', '=', request.env.company.id)
            ], limit=1)

            if not picking:
                return self._error('Stock picking not found', 404)

            return self._response({
                "success": True,
                "data": self._get_picking_data(picking)
            })

        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # CREATE RECEIPT / DELIVERY / INTERNAL TRANSFER
    # --------------------------------------------------

    def _create_picking(self, operation_type, payload):
        Picking = request.env['stock.picking']
        PickingType = request.env['stock.picking.type']
        Product = request.env['product.product']
        Partner = request.env['res.partner']
        Location = request.env['stock.location']

        lines = payload.get('lines', [])

        if not isinstance(lines, list) or not lines:
            return self._error('lines must be a non-empty array')

        company = request.env.company

        picking_type_domain = [
            ('code', '=', operation_type),
            ('company_id', '=', company.id),
            ('active', '=', True)
        ]

        warehouse_id = payload.get('warehouse_id')

        if warehouse_id:
            picking_type_domain.append(
                ('warehouse_id', '=', int(warehouse_id))
            )

        picking_type = PickingType.search(
            picking_type_domain,
            limit=1
        )

        if not picking_type:
            return self._error(
                'Operation type not found for this company'
            )

        partner_id = payload.get('partner_id')
        partner = False

        if partner_id:
            partner = Partner.browse(int(partner_id)).exists()

            if not partner:
                return self._error('Partner not found', 404)

        # Use default locations from the operation type.
        source_location_id = (
            payload.get('source_location_id')
            or picking_type.default_location_src_id.id
        )

        destination_location_id = (
            payload.get('destination_location_id')
            or picking_type.default_location_dest_id.id
        )

        if not source_location_id or not destination_location_id:
            return self._error(
                'Source and destination locations are required'
            )

        source_location = Location.browse(
            int(source_location_id)
        ).exists()

        destination_location = Location.browse(
            int(destination_location_id)
        ).exists()

        if not source_location or not destination_location:
            return self._error('Invalid source or destination location')

        move_commands = []

        for line in lines:
            product_id = line.get('product_id')
            quantity = line.get('quantity')

            if not product_id or quantity is None:
                return self._error(
                    'Each line requires product_id and quantity'
                )

            try:
                quantity = float(quantity)
            except (ValueError, TypeError):
                return self._error('Invalid quantity')

            if quantity <= 0:
                return self._error('Quantity must be greater than zero')

            product = Product.browse(int(product_id)).exists()

            if not product:
                return self._error(
                    'Product ID %s not found' % product_id,
                    404
                )

            if not product.is_storable:
                return self._error(
                    'Product %s is not a storable product'
                    % product.display_name
                )

            move_commands.append((0, 0, {
                'product_id': product.id,
                'product_uom': product.uom_id.id,
                'product_uom_qty': quantity,
                'location_id': source_location.id,
                'location_dest_id': destination_location.id,
            }))

        picking_values = {
            'picking_type_id': picking_type.id,
            'location_id': source_location.id,
            'location_dest_id': destination_location.id,
            'move_ids': move_commands,
            'origin': payload.get('origin', 'Hermes API'),
        }

        if partner:
            picking_values['partner_id'] = partner.id

        if payload.get('note'):
            picking_values['note'] = payload['note']

        picking = Picking.create(picking_values)

        # Confirm the picking using Odoo's workflow.
        picking.action_confirm()

        # Try to reserve stock for outgoing/internal operations.
        if operation_type in ['outgoing', 'internal']:
            picking.action_assign()

        return self._response({
            "success": True,
            "message": "Stock operation created",
            "data": self._get_picking_data(picking)
        }, 201)

    # --------------------------------------------------
    # CREATE RECEIPT
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-receipts',
        type='http',
        auth='bearer',
        methods=['POST'],
        csrf=False
    )
    def create_stock_receipt(self, **kwargs):
        try:
            return self._create_picking(
                'incoming',
                self._get_payload()
            )
        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # CREATE DELIVERY
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-deliveries',
        type='http',
        auth='bearer',
        methods=['POST'],
        csrf=False
    )
    def create_stock_delivery(self, **kwargs):
        try:
            return self._create_picking(
                'outgoing',
                self._get_payload()
            )
        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # CREATE INTERNAL TRANSFER
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-transfers',
        type='http',
        auth='bearer',
        methods=['POST'],
        csrf=False
    )
    def create_stock_transfer(self, **kwargs):
        try:
            return self._create_picking(
                'internal',
                self._get_payload()
            )
        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # ASSIGN / RESERVE STOCK
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-pickings/<int:picking_id>/assign',
        type='http',
        auth='bearer',
        methods=['POST'],
        csrf=False
    )
    def assign_stock_picking(self, picking_id, **kwargs):
        try:
            picking = request.env['stock.picking'].search([
                ('id', '=', picking_id),
                ('company_id', '=', request.env.company.id)
            ], limit=1)

            if not picking:
                return self._error('Stock picking not found', 404)

            if picking.state in ['done', 'cancel']:
                return self._error(
                    'Cannot assign a completed or cancelled operation'
                )

            picking.action_assign()

            return self._response({
                "success": True,
                "message": "Stock assignment processed",
                "data": self._get_picking_data(picking)
            })

        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # VALIDATE PICKING
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-pickings/<int:picking_id>/validate',
        type='http',
        auth='bearer',
        methods=['POST'],
        csrf=False
    )
    def validate_stock_picking(self, picking_id, **kwargs):
        try:
            picking = request.env['stock.picking'].search([
                ('id', '=', picking_id),
                ('company_id', '=', request.env.company.id)
            ], limit=1)

            if not picking:
                return self._error('Stock picking not found', 404)

            if picking.state == 'done':
                return self._error('Operation already completed')

            if picking.state == 'cancel':
                return self._error('Cancelled operation cannot be validated')

            payload = self._get_payload()
            requested_moves = payload.get('moves', [])

            # If quantities are supplied, map them by stock.move ID.
            quantity_map = {}

            for item in requested_moves:
                move_id = int(item.get('move_id', 0))
                quantity = float(item.get('quantity', 0))

                if quantity < 0:
                    return self._error('Quantity cannot be negative')

                quantity_map[move_id] = {
                    'quantity': quantity,
                    'lot_name': item.get('lot_name')
                }

            for move in picking.move_ids:
                item = quantity_map.get(move.id, {})
                quantity = item.get(
                    'quantity',
                    move.product_uom_qty
                )
                lot_name = item.get('lot_name')

                if quantity <= 0:
                    return self._error(
                        'Processed quantity must be greater than zero'
                    )

                if move.product_id.tracking != 'none' and not lot_name:
                    return self._error(
                        'Lot/serial number is required for %s'
                        % move.product_id.display_name
                    )

                move_lines = move.move_line_ids

                if move_lines:
                    first_line = move_lines[0]

                    first_line.write({
                        'quantity': quantity,
                        'picked': True,
                    })

                    # Do not leave additional generated lines picked.
                    for extra_line in move_lines[1:]:
                        extra_line.write({
                            'quantity': 0,
                            'picked': False,
                        })

                    if lot_name:
                        first_line.write({'lot_name': lot_name})

                else:
                    line_values = {
                        'move_id': move.id,
                        'picking_id': picking.id,
                        'product_id': move.product_id.id,
                        'product_uom_id': move.product_uom.id,
                        'location_id': move.location_id.id,
                        'location_dest_id': move.location_dest_id.id,
                        'quantity': quantity,
                        'picked': True,
                    }

                    if lot_name:
                        line_values['lot_name'] = lot_name

                    request.env['stock.move.line'].create(line_values)

            result = picking.button_validate()

            # Odoo may return an action for a wizard instead of completing
            # the operation immediately.
            if isinstance(result, dict):
                return self._response({
                    "success": True,
                    "message": "Odoo requires an additional validation step",
                    "validation_action": result,
                    "data": self._get_picking_data(picking)
                })

            return self._response({
                "success": True,
                "message": "Stock operation validated",
                "data": self._get_picking_data(picking)
            })

        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # CANCEL PICKING
    # --------------------------------------------------
    # --------------------------------------------------
    # STOCK ADJUSTMENT HELPERS
    # --------------------------------------------------

    def _get_adjustment_data(self, move):
        return {
            "id": move.id,
            "reference": move.reference,
            "product_id": move.product_id.id,
            "product_name": move.product_id.display_name,
            "quantity": move.quantity,
            "uom": move.product_uom.name,
            "source_location": (
                move.location_id.complete_name
                if move.location_id else False
            ),
            "destination_location": (
                move.location_dest_id.complete_name
                if move.location_dest_id else False
            ),
            "date": str(move.date) if move.date else False,
            "state": move.state,
        }

    # --------------------------------------------------
    # CREATE STOCK ADJUSTMENT
    # --------------------------------------------------

    @http.route(
    '/api/hermes/stock-scraps',
    type='http',
    auth='bearer',
    methods=['POST'],
    csrf=False
)
    def create_stock_scrap(self, **kwargs):
        try:
            payload = self._get_payload()

            product_id = payload.get('product_id')
            location_id = payload.get('location_id')
            quantity = payload.get('quantity')

            if not product_id or not location_id or quantity is None:
                return self._error(
                    'product_id, location_id and quantity are required'
                )

            try:
                product_id = int(product_id)
                location_id = int(location_id)
                quantity = float(quantity)
            except (ValueError, TypeError):
                return self._error(
                    'Invalid product, location or quantity'
                )

            if quantity <= 0 or not math.isfinite(quantity):
                return self._error(
                    'quantity must be a valid number greater than zero'
                )

            company = request.env.company

            Product = request.env['product.product']
            Location = request.env['stock.location']
            Scrap = request.env['stock.scrap']

            # ---------------------------------------------------------
            # 1. Validate product
            # ---------------------------------------------------------
            product = Product.search([
                ('id', '=', product_id),
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id)
            ], limit=1)

            if not product:
                return self._error('Product not found', 404)

            if not product.is_storable:
                return self._error(
                    'Product must be a storable product'
                )

            # ---------------------------------------------------------
            # 2. Validate source location
            # ---------------------------------------------------------
            location = Location.search([
                ('id', '=', location_id),
                ('usage', '=', 'internal'),
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id)
            ], limit=1)

            if not location:
                return self._error(
                    'Internal source location not found',
                    404
                )

            # ---------------------------------------------------------
            # 3. Validate lot / serial
            # ---------------------------------------------------------
            lot_id = payload.get('lot_id')

            if product.tracking != 'none' and not lot_id:
                return self._error(
                    'lot_id is required for tracked products'
                )

            if lot_id:
                try:
                    lot_id = int(lot_id)
                except (ValueError, TypeError):
                    return self._error('Invalid lot_id')

                lot = request.env['stock.lot'].search([
                    ('id', '=', lot_id),
                    ('product_id', '=', product.id),
                    ('company_id', 'in', [False, company.id])
                ], limit=1)

                if not lot:
                    return self._error(
                        'Lot/serial number not found',
                        404
                    )

            # ---------------------------------------------------------
            # 4. Determine scrap location
            # ---------------------------------------------------------
            scrap_location_id = payload.get('scrap_location_id')

            if scrap_location_id:
                try:
                    scrap_location_id = int(scrap_location_id)
                except (ValueError, TypeError):
                    return self._error(
                        'Invalid scrap_location_id'
                    )

                scrap_location = Location.search([
                    ('id', '=', scrap_location_id),
                    ('usage', '=', 'inventory'),
                    '|',
                    ('company_id', '=', False),
                    ('company_id', '=', company.id)
                ], limit=1)

            else:
                # Odoo installation may not have a default scrap location.
                # Therefore, find an inventory-loss location belonging
                # to the current company.
                scrap_location = Location.search([
                    ('usage', '=', 'inventory'),
                    '|',
                    ('company_id', '=', False),
                    ('company_id', '=', company.id)
                ], limit=1)

            if not scrap_location:
                return self._error(
                    'Scrap location is not configured in Odoo'
                )

            # ---------------------------------------------------------
            # 5. Check available stock
            # ---------------------------------------------------------
            quant_domain = [
                ('product_id', '=', product.id),
                ('location_id', '=', location.id),
                ('lot_id', '=', lot_id or False),
            ]

            quants = request.env['stock.quant'].search(
                quant_domain
            )

            available_quantity = sum(
                quants.mapped('available_quantity')
            )

            if quantity > available_quantity:
                return self._error(
                    'Insufficient available stock. Available: %s'
                    % available_quantity
                )

            # ---------------------------------------------------------
            # 6. Create Odoo Scrap document
            # ---------------------------------------------------------
            scrap_values = {
                'product_id': product.id,
                'scrap_qty': quantity,
                'product_uom_id': product.uom_id.id,
                'location_id': location.id,
                'scrap_location_id': scrap_location.id,
                'company_id': company.id,
                'origin': payload.get(
                    'reason',
                    payload.get(
                        'origin',
                        'Hermes API'
                    )
                ),
            }

            if lot_id:
                scrap_values['lot_id'] = lot_id

            scrap = Scrap.create(scrap_values)

            # ---------------------------------------------------------
            # 7. Execute official Odoo Scrap workflow
            # ---------------------------------------------------------
            scrap.action_validate()

            return self._response({
                "success": True,
                "message": "Stock scrap validated",
                "data": self._get_scrap_data(scrap)
            }, 201)

        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # GET STOCK ADJUSTMENTS
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-adjustments',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_stock_adjustments(self, **kwargs):
        try:
            Move = request.env['stock.move']

            domain = [
                ('company_id', '=', request.env.company.id)
            ]

            # Odoo versions may expose an explicit inventory flag.
            # Check the field before using it in a domain.
            if 'is_inventory' in Move._fields:
                domain.append(('is_inventory', '=', True))
            else:
                domain.append(
                    ('reference', 'ilike', 'Inventory Adjustment')
                )

            product_id = request.params.get('product_id')

            if product_id:
                domain.append(('product_id', '=', int(product_id)))

            state = request.params.get('state')

            if state:
                domain.append(('state', '=', state))

            limit = min(
                max(int(request.params.get('limit', 50)), 1),
                100
            )
            offset = max(int(request.params.get('offset', 0)), 0)

            records = Move.search(
                domain,
                limit=limit,
                offset=offset,
                order='date desc'
            )

            return self._response({
                "success": True,
                "total": len(records),
                "limit": limit,
                "offset": offset,
                "data": [
                    self._get_adjustment_data(move)
                    for move in records
                ]
            })

        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # SCRAP HELPERS
    # --------------------------------------------------

    def _get_scrap_data(self, scrap):
        return {
            "id": scrap.id,
            "name": scrap.name,
            "product_id": scrap.product_id.id,
            "product_name": scrap.product_id.display_name,
            "quantity": scrap.scrap_qty,
            "uom": scrap.product_uom_id.name,
            "source_location": [
                scrap.location_id.id,
                scrap.location_id.complete_name
            ],
            "scrap_location": [
                scrap.scrap_location_id.id,
                scrap.scrap_location_id.complete_name
            ],
            "state": scrap.state,
            "origin": scrap.origin,
            "date_done": (
                str(scrap.date_done)
                if scrap.date_done else False
            ),
            "company": [
                scrap.company_id.id,
                scrap.company_id.name
            ],
        }

    # --------------------------------------------------
    # CREATE STOCK SCRAP
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-scraps',
        type='http',
        auth='bearer',
        methods=['POST'],
        csrf=False
    )
    def create_stock_scrap(self, **kwargs):
        try:
            payload = self._get_payload()

            product_id = payload.get('product_id')
            location_id = payload.get('location_id')
            quantity = payload.get('quantity')

            if not product_id or not location_id or quantity is None:
                return self._error(
                    'product_id, location_id and quantity are required'
                )

            try:
                product_id = int(product_id)
                location_id = int(location_id)
                quantity = float(quantity)
            except (ValueError, TypeError):
                return self._error('Invalid product, location or quantity')

            if quantity <= 0 or not math.isfinite(quantity):
                return self._error(
                    'quantity must be a valid number greater than zero'
                )

            company = request.env.company
            Product = request.env['product.product']
            Location = request.env['stock.location']
            Scrap = request.env['stock.scrap']

            product = Product.search([
                ('id', '=', product_id),
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id)
            ], limit=1)

            if not product:
                return self._error('Product not found', 404)

            if not product.is_storable:
                return self._error(
                    'Product must be a storable product'
                )

            location = Location.search([
                ('id', '=', location_id),
                ('usage', '=', 'internal'),
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id)
            ], limit=1)

            if not location:
                return self._error(
                    'Internal source location not found',
                    404
                )

            lot_id = payload.get('lot_id')

            if product.tracking != 'none' and not lot_id:
                return self._error(
                    'lot_id is required for tracked products'
                )

            if lot_id:
                try:
                    lot_id = int(lot_id)
                except (ValueError, TypeError):
                    return self._error('Invalid lot_id')

                lot = request.env['stock.lot'].search([
                    ('id', '=', lot_id),
                    ('product_id', '=', product.id),
                    ('company_id', 'in', [False, company.id])
                ], limit=1)

                if not lot:
                    return self._error('Lot/serial number not found', 404)

            # Find the configured scrap location.
            scrap_location_id = payload.get('scrap_location_id')

            if scrap_location_id:
                try:
                    scrap_location_id = int(scrap_location_id)
                except (ValueError, TypeError):
                    return self._error('Invalid scrap_location_id')

                scrap_location = Location.search([
                    ('id', '=', scrap_location_id),
                    ('scrap_location', '=', True),
                    '|',
                    ('company_id', '=', False),
                    ('company_id', '=', company.id)
                ], limit=1)
            else:
                scrap_location = request.env.ref(
                    'stock.scrap.stock_location_scrapped',
                    raise_if_not_found=False
                )

                if not scrap_location:
                    scrap_location = Location.search([
                        ('scrap_location', '=', True),
                        '|',
                        ('company_id', '=', False),
                        ('company_id', '=', company.id)
                    ], limit=1)

            if not scrap_location:
                return self._error(
                    'Scrap location is not configured in Odoo'
                )

            if not scrap_location.scrap_location:
                return self._error(
                    'Destination must be configured as a scrap location'
                )

            # Check available stock before creating the scrap.
            quant_domain = [
                ('product_id', '=', product.id),
                ('location_id', '=', location.id),
                ('lot_id', '=', lot_id or False),
            ]

            quants = request.env['stock.quant'].search(quant_domain)
            available_quantity = sum(quants.mapped('available_quantity'))

            if quantity > available_quantity:
                return self._error(
                    'Insufficient available stock. Available: %s'
                    % available_quantity
                )

            scrap_values = {
                'product_id': product.id,
                'scrap_qty': quantity,
                'product_uom_id': product.uom_id.id,
                'location_id': location.id,
                'scrap_location_id': scrap_location.id,
                'company_id': company.id,
                'origin': payload.get(
                    'reason',
                    payload.get('origin', 'Hermes API')
                ),
            }

            if lot_id:
                scrap_values['lot_id'] = lot_id

            scrap = Scrap.create(scrap_values)

            # Execute Odoo's official scrap workflow.
            scrap.action_validate()

            return self._response({
                "success": True,
                "message": "Stock scrap validated",
                "data": self._get_scrap_data(scrap)
            }, 201)

        except Exception as e:
            return self._error(str(e), 500)

    # --------------------------------------------------
    # GET STOCK SCRAPS
    # --------------------------------------------------

    @http.route(
        '/api/hermes/stock-scraps',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_stock_scraps(self, **kwargs):
        try:
            Scrap = request.env['stock.scrap']

            domain = [
                ('company_id', '=', request.env.company.id)
            ]

            product_id = request.params.get('product_id')

            if product_id:
                domain.append(('product_id', '=', int(product_id)))

            state = request.params.get('state')

            if state:
                domain.append(('state', '=', state))

            limit = min(
                max(int(request.params.get('limit', 50)), 1),
                100
            )
            offset = max(int(request.params.get('offset', 0)), 0)

            records = Scrap.search(
                domain,
                limit=limit,
                offset=offset,
                order='date_done desc, id desc'
            )

            return self._response({
                "success": True,
                "total": len(records),
                "limit": limit,
                "offset": offset,
                "data": [
                    self._get_scrap_data(scrap)
                    for scrap in records
                ]
            })

        except Exception as e:
            return self._error(str(e), 500)
        
    @http.route(
        '/api/hermes/stock-pickings/<int:picking_id>/cancel',
        type='http',
        auth='bearer',
        methods=['POST'],
        csrf=False
    )
    def cancel_stock_picking(self, picking_id, **kwargs):
        try:
            picking = request.env['stock.picking'].search([
                ('id', '=', picking_id),
                ('company_id', '=', request.env.company.id)
            ], limit=1)

            if not picking:
                return self._error('Stock picking not found', 404)

            if picking.state == 'done':
                return self._error(
                    'Completed operation cannot be cancelled directly'
                )

            if picking.state == 'cancel':
                return self._error('Operation is already cancelled')

            picking.action_cancel()

            return self._response({
                "success": True,
                "message": "Stock operation cancelled",
                "data": self._get_picking_data(picking)
            })

        except Exception as e:
            return self._error(str(e), 500)
