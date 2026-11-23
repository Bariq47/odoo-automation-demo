from odoo import http
from odoo.http import request


class HermesAPIController(http.Controller):

    # Public endpoint: hanya mengecek apakah API aktif.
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

    # Protected endpoint: membutuhkan Bearer API token.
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