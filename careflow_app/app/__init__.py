"""
CareFlow AI - Main Application Package
Flask + PostgreSQL + SQLAlchemy
"""

import os
from flask import Flask
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_login import LoginManager
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize extensions
db = SQLAlchemy()
migrate = Migrate()
login_manager = LoginManager()
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Please sign in to access CareFlow AI'
login_manager.login_message_category = 'info'

def create_app(config_name=None):
    """Application factory pattern"""
    app = Flask(__name__, 
                template_folder='templates',
                static_folder='static')
    
    # Configuration
    app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'dev-secret-change-in-production')
    app.config['SQLALCHEMY_DATABASE_URI'] = os.environ.get('DATABASE_URL', 'postgresql://postgres:postgres@localhost:5432/careflow_ai')
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['SQLALCHEMY_ENGINE_OPTIONS'] = {
        'pool_pre_ping': True,
        'pool_recycle': 300,
    }
    
    # Initialize extensions with app
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    
    # Register blueprints
    from app.routes.main import main_bp
    from app.routes.auth import auth_bp
    from app.routes.api import api_bp
    from app.routes.dashboard import dashboard_bp
    from app.routes.patients import patients_bp
    from app.routes.beds import beds_bp
    from app.routes.nursing import nursing_bp
    from app.routes.ai_assistant import ai_bp
    from app.routes.comms import comms_bp
    from app.routes.reports import reports_bp
    
    app.register_blueprint(main_bp)
    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(dashboard_bp, url_prefix='/dashboard')
    app.register_blueprint(patients_bp, url_prefix='/patients')
    app.register_blueprint(beds_bp, url_prefix='/beds')
    app.register_blueprint(nursing_bp, url_prefix='/nursing')
    app.register_blueprint(ai_bp, url_prefix='/ai')
    app.register_blueprint(comms_bp, url_prefix='/comms')
    app.register_blueprint(reports_bp, url_prefix='/reports')
    
    # Template context processors
    @app.context_processor
    def inject_globals():
        return {
            'app_name': os.environ.get('APP_NAME', 'CareFlow AI'),
            'app_version': os.environ.get('APP_VERSION', '2.0.0'),
        }
    
    # Error handlers
    @app.errorhandler(404)
    def not_found_error(error):
        return render_template('errors/404.html'), 404
    
    @app.errorhandler(500)
    def internal_error(error):
        db.session.rollback()
        return render_template('errors/500.html'), 500
    
    # Health check endpoint
    @app.route('/health')
    def health_check():
        return {'status': 'healthy', 'service': 'careflow-ai'}, 200
    
    # Create tables if they don't exist (for development)
    with app.app_context():
        try:
            db.create_all()
        except Exception as e:
            app.logger.warning(f"Could not create tables: {e}")
    
    return app

# Import models to register them with SQLAlchemy
from app.models import (User, Patient, Visit, Billing, Bed, 
                         NursingTask, HandoverNote, ClinicalNote,
                         BottleneckAlert, Notification, ChatMessage,
                         ActivityLog, Department, Ward, Service)

# Make db available for import
__all__ = ['create_app', 'db', 'migrate', 'login_manager']