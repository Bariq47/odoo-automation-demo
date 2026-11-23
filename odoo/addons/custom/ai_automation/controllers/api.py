
from odoo import http
from odoo.http import request


class HermesAPIController(http.Controller):

    # ==========================================
    # 1. HEALTH CHECK
    # ==========================================

    @http.route(
        '/api/hermes/health',
        type='http',
        auth='public',
        methods=['GET'],
        csrf=False
    )
    def health_check(self):
        return request.make_json_response({
            'success': True,
            'service': 'Odoo Hermes Integration API',
            'status': 'running',
            'odoo_version': '19.0'
        })

    # ==========================================
    # 2. GET PRODUCTS
    # ==========================================

    @http.route(
        '/api/hermes/products',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_products(self, **kwargs):

        products = request.env['product.product'].search_read(
            domain=[('active', '=', True)],
            fields=[
                'id',
                'name',
                'default_code',
                'list_price',
                'active'
            ],
            limit=50,
            order='name asc'
        )

        return request.make_json_response({
            'success': True,
            'total': len(products),
            'data': products
        })

    # ==========================================
    # 3. GET CUSTOMERS AND VENDORS
    # ==========================================

    @http.route(
        '/api/hermes/partners',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_partners(self, **kwargs):

        partner_type = request.httprequest.args.get(
            'type', 'all'
        ).lower()

        domain = [('active', '=', True)]

        if partner_type == 'customer':
            domain.append(('customer_rank', '>', 0))

        elif partner_type == 'vendor':
            domain.append(('supplier_rank', '>', 0))

        elif partner_type != 'all':
            return request.make_json_response({
                'success': False,
                'message': 'Invalid type. Use customer, vendor, or all.'
            }, status=400)

        partners = request.env['res.partner'].search_read(
            domain=domain,
            fields=[
                'id',
                'name',
                'email',
                'phone',
                'mobile',
                'city',
                'company_type',
                'customer_rank',
                'supplier_rank',
                'active'
            ],
            limit=50,
            order='name asc'
        )

        return request.make_json_response({
            'success': True,
            'type': partner_type,
            'total': len(partners),
            'data': partners
        })

    # ==========================================
    # 4. GET PARTNER DETAIL
    # ==========================================

    @http.route(
        '/api/hermes/partners/<int:partner_id>',
        type='http',
        auth='bearer',
        methods=['GET'],
        csrf=False
    )
    def get_partner_detail(self, partner_id, **kwargs):

        partner = request.env['res.partner'].search_read(
            domain=[
                ('id', '=', partner_id),
                ('active', '=', True)
            ],
            fields=[
                'id',
                'name',
                'email',
                'phone',
                'mobile',
                'street',
                'street2',
                'city',
                'zip',
                'state_id',
                'country_id',
                'vat',
                'company_type',
                'customer_rank',
                'supplier_rank',
                'active'
            ],
            limit=1
        )

        if not partner:
            return request.make_json_response({
                'success': False,
                'message': 'Partner not found'
            }, status=404)

        return request.make_json_response({
            'success': True,
            'data': partner[0]
        })
