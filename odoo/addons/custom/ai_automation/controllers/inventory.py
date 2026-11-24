
from odoo import http
from odoo.http import request


class HermesInventoryController(http.Controller):

    # ==========================================
    # 1. GET STOCK
    # ==========================================

    @http.route(
        '/api/hermes/stock',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_stock(self, **kwargs):

        args = request.httprequest.args

        product_id = args.get('product_id')
        warehouse_id = args.get('warehouse_id')
        limit = min(max(int(args.get('limit', 50)), 1), 200)
        offset = max(int(args.get('offset', 0)), 0)

        domain = [
            ('location_id.usage', '=', 'internal'),
            ('quantity', '!=', 0)
        ]

        if product_id:
            domain.append(('product_id', '=', int(product_id)))

        if warehouse_id:
            warehouse = request.env['stock.warehouse'].browse(
                int(warehouse_id)
            ).exists()

            if not warehouse:
                return request.make_json_response({
                    'success': False,
                    'message': 'Warehouse not found'
                }, status=404)

            domain.append((
                'location_id',
                'child_of',
                warehouse.view_location_id.id
            ))

        quants = request.env['stock.quant'].search(
            domain,
            limit=limit,
            offset=offset,
            order='product_id asc'
        )

        data = []

        for quant in quants:
            data.append({
                'product_id': quant.product_id.id,
                'product_name': quant.product_id.display_name,
                'default_code': quant.product_id.default_code,
                'location_id': quant.location_id.id,
                'location_name': quant.location_id.complete_name,
                'quantity': quant.quantity,
                'reserved_quantity': quant.reserved_quantity,
                'available_quantity': (
                    quant.quantity - quant.reserved_quantity
                ),
                'uom': quant.product_uom_id.name,
            })

        return request.make_json_response({
            'success': True,
            'total': len(data),
            'limit': limit,
            'offset': offset,
            'data': data
        })

    # ==========================================
    # 2. GET STOCK BY PRODUCT
    # ==========================================

    @http.route(
        '/api/hermes/stock/<int:product_id>',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_stock_by_product(self, product_id, **kwargs):

        product = request.env['product.product'].browse(
            product_id
        ).exists()

        if not product:
            return request.make_json_response({
                'success': False,
                'message': 'Product not found'
            }, status=404)

        quants = request.env['stock.quant'].search([
            ('product_id', '=', product.id),
            ('location_id.usage', '=', 'internal')
        ])

        data = []

        for quant in quants:
            data.append({
                'location_id': quant.location_id.id,
                'location_name': quant.location_id.complete_name,
                'quantity': quant.quantity,
                'reserved_quantity': quant.reserved_quantity,
                'available_quantity': (
                    quant.quantity - quant.reserved_quantity
                )
            })

        return request.make_json_response({
            'success': True,
            'product': {
                'id': product.id,
                'name': product.display_name,
                'default_code': product.default_code,
                'uom': product.uom_id.name,
            },
            'data': data
        })

    # ==========================================
    # 3. GET WAREHOUSES
    # ==========================================

    @http.route(
        '/api/hermes/warehouses',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_warehouses(self, **kwargs):

        warehouses = request.env['stock.warehouse'].search_read(
            domain=[],
            fields=[
                'id',
                'name',
                'code',
                'company_id',
                'partner_id',
                'view_location_id'
            ],
            limit=100,
            order='name asc'
        )

        return request.make_json_response({
            'success': True,
            'total': len(warehouses),
            'data': warehouses
        })

    # ==========================================
    # 4. GET LOCATIONS
    # ==========================================

    @http.route(
        '/api/hermes/locations',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_locations(self, **kwargs):

        args = request.httprequest.args

        warehouse_id = args.get('warehouse_id')

        domain = [
            ('usage', '=', 'internal')
        ]

        if warehouse_id:
            warehouse = request.env['stock.warehouse'].browse(
                int(warehouse_id)
            ).exists()

            if not warehouse:
                return request.make_json_response({
                    'success': False,
                    'message': 'Warehouse not found'
                }, status=404)

            domain.append((
                'id',
                'child_of',
                warehouse.view_location_id.id
            ))

        locations = request.env['stock.location'].search_read(
            domain=domain,
            fields=[
                'id',
                'name',
                'complete_name',
                'location_id',
                'warehouse_id',
                'usage',
                'active'
            ],
            limit=200,
            order='complete_name asc'
        )

        return request.make_json_response({
            'success': True,
            'total': len(locations),
            'data': locations
        })

    # ==========================================
    # 5. GET STOCK MOVES
    # ==========================================

    @http.route(
        '/api/hermes/stock-moves',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_stock_moves(self, **kwargs):

        args = request.httprequest.args

        product_id = args.get('product_id')
        limit = min(max(int(args.get('limit', 50)), 1), 200)
        offset = max(int(args.get('offset', 0)), 0)

        domain = [
            ('state', '=', 'done')
        ]

        if product_id:
            domain.append((
                'product_id',
                '=',
                int(product_id)
            ))

        moves = request.env['stock.move'].search_read(
            domain=domain,
            fields=[
                'id',
                'name',
                'reference',
                'product_id',
                'product_uom_qty',
                'product_uom',
                'location_id',
                'location_dest_id',
                'date',
                'state',
                'picking_id',
                'company_id'
            ],
            limit=limit,
            offset=offset,
            order='date desc'
        )

        return request.make_json_response({
            'success': True,
            'total': len(moves),
            'limit': limit,
            'offset': offset,
            'data': moves
        })
