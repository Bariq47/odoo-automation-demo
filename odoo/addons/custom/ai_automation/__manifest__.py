{
    'name': 'AI Automation API',
    'version': '19.0.1.0.0',
    'category': 'Technical',
    'summary': 'API integration between Odoo and Hermes AI Agent',
    'description': """
        AI Automation Integration
        =========================
        Provides secure API endpoints for external AI agents
        such as Hermes to interact with Odoo.
    """,
    'author': 'Custom Development',
    'license': 'LGPL-3',
    'depends': [
        'base',
        'sale_management',
        'stock',
        'purchase',
        'account',
    ],
    'data': [],
    'installable': True,
    'application': True,
    'auto_install': False,
}