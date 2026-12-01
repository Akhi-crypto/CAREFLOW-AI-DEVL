"""
CareFlow AI - Beds & Ward Management Routes
Real-time bed allocation, ward maps, transfer management
"""

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, case
from datetime import datetime
from app import db
from app.models import Bed, Ward, Patient, ActivityLog, Department

beds_bp = Blueprint('beds', __name__)

@beds_bp.route('/')
@login_required
def index():
    """Bed management overview - ward map"""
    if current_user.role == 'family':
        return redirect(url_for('dashboard.family_portal'))
    
    wards = Ward.query.filter_by(is_active=True).order_by(Ward.ward_type, Ward.name).all()
    
    # Summary stats
    total_beds = Bed.query.count()
    occupied = Bed.query.filter_by(status='Occupied').count()
    available = Bed.query.filter_by(status='Available').count()
    cleaning = Bed.query.filter_by(status='Cleaning').count()
    maintenance = Bed.query.filter_by(status='Maintenance').count()
    
    return render_template('beds/index.html',
        wards=wards,
        total_beds=total_beds,
        occupied=occupied,
        available=available,
        cleaning=cleaning,
        maintenance=maintenance)

@beds_bp.route('/ward/<int:ward_id>')
@login_required
def ward_detail(ward_id):
    """Detailed view of a specific ward"""
    ward = Ward.query.get_or_404(ward_id)
    beds = Bed.query.filter_by(ward_id=ward_id).order_by(Bed.bed_number).all()
    
    return render_template('beds/ward_detail.html', ward=ward, beds=beds)

@beds_bp.route('/allocate', methods=['GET', 'POST'])
@login_required
def allocate():
    """Allocate bed to patient"""
    if current_user.role not in ['admin', 'head_nurse', 'doctor']:
        flash('Not authorized', 'error')
        return redirect(url_for('beds.index'))
    
    if request.method == 'POST':
        patient_id = request.form.get('patient_id')
        bed_id = request.form.get('bed_id')
        
        patient = Patient.query.get_or_404(patient_id)
        bed = Bed.query.get_or_404(bed_id)
        
        if bed.status != 'Available':
            flash('Bed is not available', 'error')
            return redirect(url_for('beds.allocate'))
        
        # Free current bed if any
        if patient.bed:
            patient.bed.discharge()
        
        # Assign new bed
        bed.occupy(patient.id)
        
        db.session.commit()
        
        # Log activity
        log = ActivityLog(
            log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
            actor_id=current_user.id,
            action=f'Allocated bed {bed.bed_number} to patient {patient.name} ({patient.patient_id})',
            entity_type='bed',
            entity_id=bed.id
        )
        db.session.add(log)
        db.session.commit()
        
        flash(f'Bed {bed.bed_number} allocated to {patient.name}', 'success')
        return redirect(url_for('patients.view', patient_id=patient.id))
    
    # GET - show allocation form
    # Patients without beds
    patients_without_beds = Patient.query.filter(
        Patient.status == 'Admitted',
        Patient.bed_id.is_(None)
    ).all()
    
    # Available beds
    available_beds = Bed.query.filter_by(status='Available').all()
    wards = Ward.query.filter_by(is_active=True).all()
    
    return render_template('beds/allocate.html',
        patients=patients_without_beds,
        available_beds=available_beds,
        wards=wards)

@beds_bp.route('/<int:bed_id>/release', methods=['POST'])
@login_required
def release(bed_id):
    """Release bed (mark as cleaning after discharge)"""
    if current_user.role not in ['admin', 'head_nurse', 'doctor']:
        return jsonify({'error': 'Not authorized'}), 403
    
    bed = Bed.query.get_or_404(bed_id)
    
    if bed.status != 'Occupied':
        return jsonify({'error': 'Bed is not occupied'}), 400
    
    patient_name = bed.patient.name if bed.patient else 'Unknown'
    bed.discharge()
    
    # Log activity
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'Released bed {bed.bed_number} from {patient_name} (marked for cleaning)',
        entity_type='bed',
        entity_id=bed.id
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({'success': True, 'message': f'Bed {bed.bed_number} released for cleaning'})

@beds_bp.route('/<int:bed_id>/clean', methods=['POST'])
@login_required
def mark_clean(bed_id):
    """Mark bed as clean/available after cleaning"""
    if current_user.role not in ['admin', 'head_nurse']:
        return jsonify({'error': 'Not authorized'}), 403
    
    bed = Bed.query.get_or_404(bed_id)
    
    if bed.status != 'Cleaning':
        return jsonify({'error': 'Bed is not in cleaning status'}), 400
    
    bed.mark_available()
    
    # Log activity
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'Marked bed {bed.bed_number} as Available after cleaning',
        entity_type='bed',
        entity_id=bed.id
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({'success': True, 'message': f'Bed {bed.bed_number} is now Available'})

@beds_bp.route('/<int:bed_id>/maintenance', methods=['POST'])
@login_required
def maintenance(bed_id):
    """Put bed in/out of maintenance"""
    if current_user.role != 'admin':
        return jsonify({'error': 'Not authorized'}), 403
    
    bed = Bed.query.get_or_404(bed_id)
    
    if bed.status == 'Maintenance':
        bed.status = 'Available'
        action = 'returned to Available from Maintenance'
    else:
        if bed.status == 'Occupied':
            return jsonify({'error': 'Cannot put occupied bed in maintenance'}), 400
        bed.status = 'Maintenance'
        action = 'placed in Maintenance'
    
    # Log activity
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'Bed {bed.bed_number} {action}',
        entity_type='bed',
        entity_id=bed.id
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({'success': True, 'status': bed.status})

# API endpoints for real-time updates
@beds_bp.route('/api/occupancy')
@login_required
def api_occupancy():
    """Real-time bed occupancy data"""
    wards = Ward.query.filter_by(is_active=True).all()
    data = [{
        'ward_id': w.id,
        'ward_name': w.name,
        'ward_type': w.ward_type,
        'total': w.total_beds,
        'occupied': w.occupied_count,
        'available': w.available_count,
        'cleaning': Bed.query.filter_by(ward_id=w.id, status='Cleaning').count(),
        'maintenance': Bed.query.filter_by(ward_id=w.id, status='Maintenance').count(),
        'occupancy_rate': w.occupancy_rate
    } for w in wards]
    return jsonify(data)

@beds_bp.route('/api/beds')
@login_required
def api_beds():
    """Get all beds with patient info"""
    beds = Bed.query.all()
    return jsonify([{
        'id': b.id,
        'bed_number': b.bed_number,
        'ward_id': b.ward_id,
        'ward_name': b.ward.name if b.ward else None,
        'bed_type': b.bed_type,
        'status': b.status,
        'patient_id': b.patient_id,
        'patient_name': b.patient.name if b.patient else None,
        'patient_severity': b.patient.severity if b.patient else None,
        'admission_date': b.admission_date.isoformat() if b.admission_date else None
    } for b in beds])

@beds_bp.route('/api/available-for-patient/<int:patient_id>')
@login_required
def api_available_for_patient(patient_id):
    """Get available beds suitable for a patient based on severity"""
    patient = Patient.query.get_or_404(patient_id)
    
    # Determine preferred ward type based on severity
    if patient.severity == 'Critical':
        preferred_types = ['ICU', 'Emergency']
    elif patient.severity == 'Moderate':
        preferred_types = ['Specialty', 'Emergency']
    else:
        preferred_types = ['General', 'Specialty']
    
    # First try preferred wards
    beds = Bed.query.join(Ward).filter(
        Bed.status == 'Available',
        Ward.ward_type.in_(preferred_types)
    ).all()
    
    # If none, show all available
    if not beds:
        beds = Bed.query.filter_by(status='Available').all()
    
    return jsonify([{
        'id': b.id,
        'bed_number': b.bed_number,
        'ward_name': b.ward.name if b.ward else None,
        'ward_type': b.ward.ward_type if b.ward else None,
        'bed_type': b.bed_type
    } for b in beds])