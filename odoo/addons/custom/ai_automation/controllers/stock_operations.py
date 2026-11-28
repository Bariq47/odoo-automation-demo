
import logging
import math

from odoo import http
from odoo.http import request

_logger = logging.getLogger(__name__)


class HermesStockOperationsController(http.Controller):

    # ==========================================================
    # 1. COMMON HELPERS
    # ==========================================================

    def _response(self, data, status=200):
        return request.make_json_response(data, status=status)

    def _error(self, message, status=400):
        return self._response({
            "success": False,
            "error": message
        }, status)

    def _log_exception(self, message):
        _logger.exception("%s", message)

    def _get_payload(self):
        payload = request.httprequest.get_json(silent=True)
        return payload if isinstance(payload, dict) else {}

    def _to_int(self, value, field_name):
        try:
            result = int(value)
            if result <= 0:
                raise ValueError
            return result
        except (ValueError, TypeError, OverflowError):
            raise ValueError("%s must be a positive integer" % field_name)

    def _to_quantity(self, value, field_name="quantity"):
        try:
            result = float(value)
        except (ValueError, TypeError, OverflowError):
            raise ValueError("%s must be a valid number" % field_name)

        if not math.isfinite(result) or result <= 0:
            raise ValueError(
                "%s must be a finite number greater than zero"
                % field_name
            )

        return result

    def _get_pagination(self):
        try:
            limit = int(request.params.get('limit', 50))
            offset = int(request.params.get('offset', 0))
        except (ValueError, TypeError, OverflowError):
            raise ValueError("Invalid limit or offset")

        if limit < 1:
            limit = 1

        limit = min(limit, 100)
        offset = max(offset, 0)

        return limit, offset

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

    # ==========================================================
    # 2. GET STOCK PICKINGS
    # ==========================================================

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

            allowed_types = [
                'incoming',
                'outgoing',
                'internal'
            ]

            allowed_states = [
                'draft',
                'waiting',
                'confirmed',
                'assigned',
                'done',
                'cancel'
            ]

            if picking_type:
                if picking_type not in allowed_types:
                    return self._error(
                        'Invalid picking type',
                        400
                    )

                domain.append(
                    ('picking_type_code', '=', picking_type)
                )

            if state:
                if state not in allowed_states:
                    return self._error(
                        'Invalid picking state',
                        400
                    )

                domain.append(('state', '=', state))

            limit, offset = self._get_pagination()

            total = Picking.search_count(domain)

            records = Picking.search(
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
                    self._get_picking_data(picking)
                    for picking in records
                ]
            })

        except ValueError as e:
            return self._error(str(e), 400)

        except Exception:
            self._log_exception('Failed to retrieve stock pickings')
            return self._error(
                'Failed to retrieve stock pickings',
                500
            )

    # ==========================================================
    # 3. GET PICKING DETAIL
    # ==========================================================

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
                return self._error(
                    'Stock picking not found',
                    404
                )

            return self._response({
                "success": True,
                "data": self._get_picking_data(picking)
            })

        except Exception:
            self._log_exception('Failed to retrieve stock picking')
            return self._error(
                'Failed to retrieve stock picking',
                500
            )

    # ==========================================================
    # 4. CREATE RECEIPT / DELIVERY / INTERNAL TRANSFER
    # ==========================================================

    def _create_picking(self, operation_type, payload):

        Picking = request.env['stock.picking']
        PickingType = request.env['stock.picking.type']
        Product = request.env['product.product']
        Partner = request.env['res.partner']
        Location = request.env['stock.location']

        company = request.env.company

        lines = payload.get('lines', [])

        if not isinstance(lines, list) or not lines:
            return self._error(
                'lines must be a non-empty array'
            )

        # ------------------------------------------------------
        # Find operation type
        # ------------------------------------------------------

        picking_type_domain = [
            ('code', '=', operation_type),
            ('company_id', '=', company.id),
            ('active', '=', True)
        ]

        warehouse_id = payload.get('warehouse_id')

        if warehouse_id:
            try:
                warehouse_id = self._to_int(
                    warehouse_id,
                    'warehouse_id'
                )
            except ValueError as e:
                return self._error(str(e))

            picking_type_domain.append(
                ('warehouse_id', '=', warehouse_id)
            )

        picking_type = PickingType.search(
            picking_type_domain,
            limit=1
        )

        if not picking_type:
            return self._error(
                'Operation type not found for this company',
                404
            )

        # ------------------------------------------------------
        # Validate partner
        # ------------------------------------------------------

        partner = False
        partner_id = payload.get('partner_id')

        if partner_id:
            try:
                partner_id = self._to_int(
                    partner_id,
                    'partner_id'
                )
            except ValueError as e:
                return self._error(str(e))

            partner = Partner.search([
                ('id', '=', partner_id),
                ('active', '=', True)
            ], limit=1)

            if not partner:
                return self._error(
                    'Partner not found',
                    404
                )

        # ------------------------------------------------------
        # Determine source and destination locations
        # ------------------------------------------------------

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

        try:
            source_location_id = self._to_int(
                source_location_id,
                'source_location_id'
            )

            destination_location_id = self._to_int(
                destination_location_id,
                'destination_location_id'
            )

        except ValueError as e:
            return self._error(str(e))

        location_domain = [
            '|',
            ('company_id', '=', False),
            ('company_id', '=', company.id)
        ]

        source_location = Location.search(
            [
                ('id', '=', source_location_id)
            ] + location_domain,
            limit=1
        )

        destination_location = Location.search(
            [
                ('id', '=', destination_location_id)
            ] + location_domain,
            limit=1
        )

        if not source_location or not destination_location:
            return self._error(
                'Invalid source or destination location',
                404
            )

        if source_location.usage == 'view':
            return self._error(
                'Source location cannot be a view location'
            )

        if destination_location.usage == 'view':
            return self._error(
                'Destination location cannot be a view location'
            )

        # ------------------------------------------------------
        # Validate location usage by operation
        # ------------------------------------------------------

        if operation_type == 'incoming':
            if source_location.usage != 'supplier':
                return self._error(
                    'Receipt source must be a supplier location'
                )

            if destination_location.usage != 'internal':
                return self._error(
                    'Receipt destination must be an internal location'
                )

        elif operation_type == 'outgoing':
            if source_location.usage != 'internal':
                return self._error(
                    'Delivery source must be an internal location'
                )

            if destination_location.usage != 'customer':
                return self._error(
                    'Delivery destination must be a customer location'
                )

        elif operation_type == 'internal':
            if source_location.usage != 'internal':
                return self._error(
                    'Transfer source must be an internal location'
                )

            if destination_location.usage != 'internal':
                return self._error(
                    'Transfer destination must be an internal location'
                )

        # ------------------------------------------------------
        # Create stock move commands
        # ------------------------------------------------------

        move_commands = []

        for index, line in enumerate(lines):

            if not isinstance(line, dict):
                return self._error(
                    'Each line must be an object'
                )

            product_id = line.get('product_id')
            quantity = line.get('quantity')

            if not product_id or quantity is None:
                return self._error(
                    'Each line requires product_id and quantity'
                )

            try:
                product_id = self._to_int(
                    product_id,
                    'product_id'
                )

                quantity = self._to_quantity(quantity)

            except ValueError as e:
                return self._error(str(e))

            product = Product.search([
                ('id', '=', product_id),
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id)
            ], limit=1)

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

        # ------------------------------------------------------
        # Create picking
        # ------------------------------------------------------

        picking_values = {
            'picking_type_id': picking_type.id,
            'location_id': source_location.id,
            'location_dest_id': destination_location.id,
            'move_ids': move_commands,
            'origin': payload.get('origin') or 'Hermes API',
        }

        if partner:
            picking_values['partner_id'] = partner.id

        if payload.get('note'):
            picking_values['note'] = payload['note']

        picking = Picking.create(picking_values)

        # Confirm Odoo workflow
        picking.action_confirm()

        # Try reserve stock for outgoing/internal operations
        if operation_type in ['outgoing', 'internal']:
            picking.action_assign()

        return self._response({
            "success": True,
            "message": "Stock operation created",
            "data": self._get_picking_data(picking)
        }, 201)

    # ==========================================================
    # 5. CREATE STOCK RECEIPT
    # ==========================================================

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

        except Exception:
            self._log_exception('Failed to create stock receipt')
            return self._error(
                'Failed to create stock receipt',
                500
            )

    # ==========================================================
    # 6. CREATE STOCK DELIVERY
    # ==========================================================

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

        except Exception:
            self._log_exception('Failed to create stock delivery')
            return self._error(
                'Failed to create stock delivery',
                500
            )

    # ==========================================================
    # 7. CREATE INTERNAL TRANSFER
    # ==========================================================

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

        except Exception:
            self._log_exception('Failed to create internal transfer')
            return self._error(
                'Failed to create internal transfer',
                500
            )

    # ==========================================================
    # 8. ASSIGN / RESERVE STOCK
    # ==========================================================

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
                return self._error(
                    'Stock picking not found',
                    404
                )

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

        except Exception:
            self._log_exception('Failed to assign stock picking')
            return self._error(
                'Failed to assign stock picking',
                500
            )

    # ==========================================================
    # 9. VALIDATE PICKING
    # ==========================================================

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
                return self._error(
                    'Stock picking not found',
                    404
                )

            if picking.state == 'done':
                return self._error(
                    'Operation already completed'
                )

            if picking.state == 'cancel':
                return self._error(
                    'Cancelled operation cannot be validated'
                )

            payload = self._get_payload()
            requested_moves = payload.get('moves', [])

            if not isinstance(requested_moves, list):
                return self._error(
                    'moves must be an array'
                )

            # --------------------------------------------------
            # Map requested quantities by stock.move ID
            # --------------------------------------------------

            quantity_map = {}

            for item in requested_moves:

                if not isinstance(item, dict):
                    return self._error(
                        'Each move must be an object'
                    )

                try:
                    move_id = self._to_int(
                        item.get('move_id'),
                        'move_id'
                    )

                    quantity = self._to_quantity(
                        item.get('quantity')
                    )

                except ValueError as e:
                    return self._error(str(e))

                move = picking.move_ids.filtered(
                    lambda m: m.id == move_id
                )

                if not move:
                    return self._error(
                        'Move ID %s does not belong to this picking'
                        % move_id
                    )

                if move_id in quantity_map:
                    return self._error(
                        'Duplicate move_id: %s' % move_id
                    )

                lot_id = item.get('lot_id')
                lot_name = item.get('lot_name')

                if lot_id and lot_name:
                    return self._error(
                        'Use either lot_id or lot_name, not both'
                    )

                if lot_id:
                    try:
                        lot_id = self._to_int(
                            lot_id,
                            'lot_id'
                        )
                    except ValueError as e:
                        return self._error(str(e))

                    lot = request.env['stock.lot'].search([
                        ('id', '=', lot_id),
                        ('product_id', '=', move.product_id.id),
                        ('company_id', 'in', [
                            False,
                            picking.company_id.id
                        ])
                    ], limit=1)

                    if not lot:
                        return self._error(
                            'Lot/serial number not found',
                            404
                        )

                quantity_map[move_id] = {
                    'quantity': quantity,
                    'lot_id': lot_id,
                    'lot_name': lot_name,
                }

            # --------------------------------------------------
            # Process each stock move
            # --------------------------------------------------

            for move in picking.move_ids:

                item = quantity_map.get(move.id, {})

                quantity = item.get(
                    'quantity',
                    move.product_uom_qty
                )

                lot_id = item.get('lot_id')
                lot_name = item.get('lot_name')

                if not math.isfinite(quantity) or quantity <= 0:
                    return self._error(
                        'Processed quantity must be greater than zero'
                    )

                if move.product_id.tracking != 'none':
                    if not lot_id and not lot_name:
                        return self._error(
                            'Lot/serial number is required for %s'
                            % move.product_id.display_name
                        )

                # A single serial number represents one unit.
                if (
                    move.product_id.tracking == 'serial'
                    and quantity != 1
                ):
                    return self._error(
                        'Serial-tracked products must be processed '
                        'one serial number per move line'
                    )

                move_lines = move.move_line_ids

                if move_lines:
                    first_line = move_lines[0]

                    line_values = {
                        'quantity': quantity,
                        'picked': True,
                    }

                    if lot_id:
                        line_values['lot_id'] = lot_id
                        line_values['lot_name'] = False

                    elif lot_name:
                        line_values['lot_id'] = False
                        line_values['lot_name'] = lot_name

                    first_line.write(line_values)

                    # Clear additional automatically generated lines.
                    for extra_line in move_lines[1:]:
                        extra_line.write({
                            'quantity': 0,
                            'picked': False,
                        })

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

                    if lot_id:
                        line_values['lot_id'] = lot_id

                    elif lot_name:
                        line_values['lot_name'] = lot_name

                    request.env['stock.move.line'].create(
                        line_values
                    )

            # --------------------------------------------------
            # Execute official Odoo validation
            # --------------------------------------------------

            result = picking.button_validate()

            # Odoo may return a wizard action.
            if isinstance(result, dict):
                return self._response({
                    "success": False,
                    "requires_additional_step": True,
                    "message": (
                        "Odoo requires an additional validation step"
                    ),
                    "validation_action": result,
                    "data": self._get_picking_data(picking)
                }, 409)

            if picking.state != 'done':
                return self._response({
                    "success": False,
                    "message": (
                        "Picking validation did not complete"
                    ),
                    "data": self._get_picking_data(picking)
                }, 409)

            return self._response({
                "success": True,
                "message": "Stock operation validated",
                "data": self._get_picking_data(picking)
            })

        except Exception:
            self._log_exception('Failed to validate stock picking')
            return self._error(
                'Failed to validate stock picking. Check Odoo server logs.',
                500
            )

    # ==========================================================
    # 10. CANCEL PICKING
    # ==========================================================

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
                return self._error(
                    'Stock picking not found',
                    404
                )

            if picking.state == 'done':
                return self._error(
                    'Completed operation cannot be cancelled directly'
                )

            if picking.state == 'cancel':
                return self._error(
                    'Operation is already cancelled'
                )

            picking.action_cancel()

            return self._response({
                "success": True,
                "message": "Stock operation cancelled",
                "data": self._get_picking_data(picking)
            })

        except Exception:
            self._log_exception('Failed to cancel stock picking')
            return self._error(
                'Failed to cancel stock picking',
                500
            )

    # ==========================================================
    # 11. GET STOCK ADJUSTMENTS
    # ==========================================================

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

            if 'is_inventory' not in Move._fields:
                return self._error(
                    'Inventory adjustment identification is not '
                    'supported by the current stock.move model',
                    501
                )

            domain = [
                ('company_id', '=', request.env.company.id),
                ('is_inventory', '=', True)
            ]

            product_id = request.params.get('product_id')

            if product_id:
                try:
                    product_id = self._to_int(
                        product_id,
                        'product_id'
                    )
                except ValueError as e:
                    return self._error(str(e))

                domain.append(
                    ('product_id', '=', product_id)
                )

            state = request.params.get('state')

            if state:
                allowed_states = [
                    'draft',
                    'waiting',
                    'confirmed',
                    'partially_available',
                    'assigned',
                    'done',
                    'cancel'
                ]

                if state not in allowed_states:
                    return self._error(
                        'Invalid stock move state'
                    )

                domain.append(
                    ('state', '=', state)
                )

            limit, offset = self._get_pagination()

            total = Move.search_count(domain)

            records = Move.search(
                domain,
                limit=limit,
                offset=offset,
                order='date desc, id desc'
            )

            return self._response({
                "success": True,
                "total": total,
                "limit": limit,
                "offset": offset,
                "data": [
                    self._get_adjustment_data(move)
                    for move in records
                ]
            })

        except ValueError as e:
            return self._error(str(e), 400)

        except Exception:
            self._log_exception('Failed to retrieve stock adjustments')
            return self._error(
                'Failed to retrieve stock adjustments',
                500
            )

    # ==========================================================
    # 12. CREATE STOCK SCRAP
    # ==========================================================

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
            scrap_location_id = payload.get('scrap_location_id')

            if (
                not product_id
                or not location_id
                or quantity is None
                or not scrap_location_id
            ):
                return self._error(
                    'product_id, location_id, quantity and '
                    'scrap_location_id are required'
                )

            try:
                product_id = self._to_int(
                    product_id,
                    'product_id'
                )

                location_id = self._to_int(
                    location_id,
                    'location_id'
                )

                scrap_location_id = self._to_int(
                    scrap_location_id,
                    'scrap_location_id'
                )

                quantity = self._to_quantity(quantity)

            except ValueError as e:
                return self._error(str(e))

            company = request.env.company

            Product = request.env['product.product']
            Location = request.env['stock.location']
            Scrap = request.env['stock.scrap']

            # --------------------------------------------------
            # Validate product
            # --------------------------------------------------

            product = Product.search([
                ('id', '=', product_id),
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id)
            ], limit=1)

            if not product:
                return self._error(
                    'Product not found',
                    404
                )

            if not product.is_storable:
                return self._error(
                    'Product must be a storable product'
                )

            # --------------------------------------------------
            # Validate source location
            # --------------------------------------------------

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

            # --------------------------------------------------
            # Validate scrap destination
            # --------------------------------------------------

            scrap_location = Location.search([
                ('id', '=', scrap_location_id),
                ('usage', '=', 'inventory'),
                '|',
                ('company_id', '=', False),
                ('company_id', '=', company.id)
            ], limit=1)

            if not scrap_location:
                return self._error(
                    'Inventory loss destination location not found',
                    404
                )

            # --------------------------------------------------
            # Validate lot / serial
            # --------------------------------------------------

            lot_id = payload.get('lot_id')
            lot = False

            if product.tracking != 'none' and not lot_id:
                return self._error(
                    'lot_id is required for tracked products'
                )

            if lot_id:
                try:
                    lot_id = self._to_int(
                        lot_id,
                        'lot_id'
                    )
                except ValueError as e:
                    return self._error(str(e))

                lot = request.env['stock.lot'].search([
                    ('id', '=', lot_id),
                    ('product_id', '=', product.id),
                    ('company_id', 'in', [
                        False,
                        company.id
                    ])
                ], limit=1)

                if not lot:
                    return self._error(
                        'Lot/serial number not found',
                        404
                    )

            # Serial number scrap quantity must be one.
            if (
                product.tracking == 'serial'
                and quantity != 1
            ):
                return self._error(
                    'Serial-tracked products must be scrapped '
                    'one serial number at a time'
                )

            # --------------------------------------------------
            # Check available stock
            # --------------------------------------------------

            quant_domain = [
                ('product_id', '=', product.id),
                ('location_id', '=', location.id),
                ('lot_id', '=', lot.id if lot else False),
                ('company_id', '=', company.id)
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

            # --------------------------------------------------
            # Create Odoo scrap document
            # --------------------------------------------------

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

            if lot:
                scrap_values['lot_id'] = lot.id

            scrap = Scrap.create(scrap_values)

            # --------------------------------------------------
            # Execute official Odoo scrap workflow
            # --------------------------------------------------

            scrap.action_validate()

            return self._response({
                "success": True,
                "message": "Stock scrap validated",
                "data": self._get_scrap_data(scrap)
            }, 201)

        except Exception:
            self._log_exception('Failed to create stock scrap')
            return self._error(
                'Failed to create stock scrap. Check Odoo server logs.',
                500
            )

    # ==========================================================
    # 13. GET STOCK SCRAPS
    # ==========================================================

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
                try:
                    product_id = self._to_int(
                        product_id,
                        'product_id'
                    )
                except ValueError as e:
                    return self._error(str(e))

                domain.append(
                    ('product_id', '=', product_id)
                )

            state = request.params.get('state')

            if state:
                allowed_states = [
                    'draft',
                    'done'
                ]

                if state not in allowed_states:
                    return self._error(
                        'Invalid scrap state'
                    )

                domain.append(
                    ('state', '=', state)
                )

            limit, offset = self._get_pagination()

            total = Scrap.search_count(domain)

            records = Scrap.search(
                domain,
                limit=limit,
                offset=offset,
                order='date_done desc, id desc'
            )

            return self._response({
                "success": True,
                "total": total,
                "limit": limit,
                "offset": offset,
                "data": [
                    self._get_scrap_data(scrap)
                    for scrap in records
                ]
            })

        except ValueError as e:
            return self._error(str(e), 400)

        except Exception:
            self._log_exception('Failed to retrieve stock scraps')
            return self._error(
                'Failed to retrieve stock scraps',
                500
            )
