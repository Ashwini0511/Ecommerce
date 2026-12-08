def register_blueprints(app):
    from .account import bp as account_bp
    from .admin import bp as admin_bp
    from .auth import bp as auth_bp
    from .main import bp as main_bp
    from .seller import bp as seller_bp
    from .shopping import bp as shopping_bp

    for bp in (main_bp, auth_bp, account_bp, shopping_bp, seller_bp, admin_bp):
        app.register_blueprint(bp)
