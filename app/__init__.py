from flask import Flask
from .config import Config
from .db import close_db


def create_app():
    app = Flask(__name__)
    app.config.from_object(Config)
    app.teardown_appcontext(close_db)

    from .auth import auth_bp
    from .routes.admin import admin_bp
    from .routes.business import business_bp
    from .routes.facility import facility_bp
    from .routes.auditor import auditor_bp
    from .routes.stubs import stubs_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(business_bp, url_prefix='/business')
    app.register_blueprint(facility_bp, url_prefix='/facility')
    app.register_blueprint(auditor_bp, url_prefix='/auditor')
    app.register_blueprint(stubs_bp)

    return app
