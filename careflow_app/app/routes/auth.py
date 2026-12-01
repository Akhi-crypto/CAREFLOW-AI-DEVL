"""
CareFlow AI - Authentication Routes
Login, logout, session management
"""

from flask import Blueprint, render_template, redirect, url_for, flash, request, session
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import check_password_hash
from app import db
from app.models import User

auth_bp = Blueprint('auth', __name__)

@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    """Login page with role selection"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))
    
    if request.method == 'POST':
        employee_id = request.form.get('employee_id', '').strip()
        pin = request.form.get('pin', '').strip()
        role = request.form.get('role', '').strip()
        
        if not employee_id or not pin:
            flash('Please enter both Employee ID and PIN', 'error')
            return render_template('auth/login.html')
        
        user = User.query.filter_by(employee_id=employee_id).first()
        
        if user and user.check_pin(pin):
            if user.status != 'Active':
                flash('Your account is inactive. Please contact administrator.', 'error')
                return render_template('auth/login.html')
            
            # Verify role matches (if specified)
            if role and user.role != role:
                flash('Selected role does not match your account role.', 'error')
                return render_template('auth/login.html')
            
            login_user(user, remember=True)
            user.last_login = db.func.now()
            db.session.commit()
            
            # Log activity
            from app.models import ActivityLog
            log = ActivityLog(
                log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
                actor_id=user.id,
                action=f'User {user.name} ({user.role}) logged in',
                entity_type='session',
                entity_id=user.id
            )
            db.session.add(log)
            db.session.commit()
            
            flash(f'Welcome back, {user.name}!', 'success')
            
            # Redirect based on role
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            
            # Role-based default redirect
            if user.role == 'family':
                return redirect(url_for('dashboard.family_portal'))
            return redirect(url_for('dashboard.index'))
        else:
            flash('Invalid Employee ID or PIN', 'error')
    
    # GET request - show login form
    users = User.query.filter_by(status='Active').order_by(User.role, User.name).all()
    return render_template('auth/login.html', users=users)

@auth_bp.route('/logout')
@login_required
def logout():
    """Logout user"""
    from app.models import ActivityLog
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'User {current_user.name} ({current_user.role}) logged out',
        entity_type='session',
        entity_id=current_user.id
    )
    db.session.add(log)
    db.session.commit()
    
    logout_user()
    flash('You have been signed out.', 'info')
    return redirect(url_for('auth.login'))

@auth_bp.route('/quick-login/<role>')
def quick_login(role):
    """Quick login for demo purposes"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard.index'))
    
    # Map demo roles to employee IDs
    demo_users = {
        'admin': 'ADM001',
        'head_nurse': 'HN001',
        'doctor': 'DOC001',
        'assistant_doctor': 'ADOC001',
        'nurse': 'NUR001',
        'family': 'FAM001'
    }
    
    emp_id = demo_users.get(role)
    if not emp_id:
        flash('Invalid demo role', 'error')
        return redirect(url_for('auth.login'))
    
    user = User.query.filter_by(employee_id=emp_id).first()
    if user and user.check_pin('admin123'):
        login_user(user, remember=True)
        flash(f'Demo login as {user.name} ({user.get_role_info()["label"]})', 'success')
        if user.role == 'family':
            return redirect(url_for('dashboard.family_portal'))
        return redirect(url_for('dashboard.index'))
    
    flash('Demo user not found', 'error')
    return redirect(url_for('auth.login'))

@auth_bp.route('/profile')
@login_required
def profile():
    """User profile page"""
    return render_template('auth/profile.html')

@auth_bp.route('/change-pin', methods=['GET', 'POST'])
@login_required
def change_pin():
    """Change PIN"""
    if request.method == 'POST':
        current_pin = request.form.get('current_pin')
        new_pin = request.form.get('new_pin')
        confirm_pin = request.form.get('confirm_pin')
        
        if not current_user.check_pin(current_pin):
            flash('Current PIN is incorrect', 'error')
        elif new_pin != confirm_pin:
            flash('New PINs do not match', 'error')
        elif len(new_pin) < 4:
            flash('PIN must be at least 4 characters', 'error')
        else:
            current_user.set_pin(new_pin)
            db.session.commit()
            flash('PIN updated successfully', 'success')
            return redirect(url_for('auth.profile'))
    
    return render_template('auth/change_pin.html')