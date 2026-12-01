"""
CareFlow AI - Main Routes
Public pages, landing, login redirect
"""

from flask import Blueprint, render_template, redirect, url_for, flash
from flask_login import current_user, login_required
from app import db
from app.models import Patient, Bed, BottleneckAlert, Notification

main_bp = Blueprint('main', __name__)

@main_bp.route('/')
def index():
    """Landing page - redirect to login or dashboard"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))
    return render_template('main/landing.html')

@main_bp.route('/landing')
def landing():
    """Public landing page with features overview"""
    return render_template('main/landing.html')

@main_bp.route('/features')
def features():
    """Features page"""
    return render_template('main/features.html')

@main_bp.route('/about')
def about():
    """About page"""
    return render_template('main/about.html')

@main_bp.route('/health')
def health():
    """Health check endpoint"""
    return {'status': 'healthy', 'service': 'careflow-ai'}, 200

# Error pages are handled in app factory, but we can define them here too
@main_bp.app_errorhandler(404)
def not_found(error):
    return render_template('errors/404.html'), 404

@main_bp.app_errorhandler(500)
def internal_error(error):
    db.session.rollback()
    return render_template('errors/500.html'), 500