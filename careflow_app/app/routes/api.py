"""
CareFlow AI - API Routes
RESTful API endpoints for frontend interactions
"""

from flask import Blueprint, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, or_, desc
from datetime import datetime, timedelta
from app import db
from app.models import (Patient, Visit, Billing, Bed, Ward, Department, 
                         ClinicalNote, NursingTask, Medication, Notification,
                         ChatMessage, ActivityLog, User, BottleneckAlert)

api_bp = Blueprint('api', __name__, url_prefix='/api')

# ==================== PATIENTS API ====================

@api_bp.route('/patients', methods=['GET'])
@login_required
def get_patients():
    """List patients with pagination and filters"""
    page = request.args.get('page', 1, type=int)
    per_page = min(request.args.get('per_page', 20, type=int), 100)
    search = request.args.get('search', '').strip()
    severity = request.args.get('severity')
    status = request.args.get('status')
    department_id = request.args.get('department_id', type=int)
    
    # Base query based on role
    if current_user.role == 'admin':
        query = Patient.query
    elif current_user.role == 'family':
        query = Patient.query.filter_by(id=current_user.linked_patient_id)
    elif current_user.role in ['doctor', 'assistant_doctor']:
        query = Patient.query.filter_by(assigned_doctor_id=current_user.id)
    elif current_user.role in ['nurse', 'head_nurse']:
        if current_user.role == 'head_nurse':
            query = Patient.query
        else:
            query = Patient.query.filter_by(assigned_nurse_id=current_user.id)
    else:
        return jsonify({'error': 'Not authorized'}), 403
    
    # Apply filters
    if search:
        query = query.filter(or_(
            Patient.name.ilike(f'%{search}%'),
            Patient.patient_id.ilike(f'%{search}%'),
            Patient.diagnosis.ilike(f'%{search}%')
        ))
    if severity:
        query = query.filter_by(severity=severity)
    if status:
        query = query.filter_by(status=status)
    if department_id:
        query = query.filter_by(department_id=department_id)
    
    # Order by severity priority
    query = query.order_by(
        case((Patient.severity == 'Critical', 0),
             (Patient.severity == 'Moderate', 1), else_=2),
        Patient.admission_date.desc()
    )
    
    pagination = query.paginate(page=page, per_page=per_page, error_out=False)
    
    return jsonify({
        'patients': [p.to_dict() for p in pagination.items],
        'pagination': {
            'page': pagination.page,
            'per_page': pagination.per_page,
            'total': pagination.total,
            'pages': pagination.pages,
            'has_next': pagination.has_next,
            'has_prev': pagination.has_prev
        }
    })

@api_bp.route('/patients/<int:patient_id>', methods=['GET'])
@login_required
def get_patient(patient_id):
    """Get single patient with full details"""
    # Check access
    if current_user.role == 'admin':
        patient = Patient.query.get_or_404(patient_id)
    elif current_user.role == 'family':
        patient = Patient.query.filter_by(id=patient_id, id=current_user.linked_patient_id).first_or_404()
    elif current_user.role in ['doctor', 'assistant_doctor']:
        patient = Patient.query.filter_by(id=patient_id, assigned_doctor_id=current_user.id).first_or_404()
    elif current_user.role in ['nurse', 'head_nurse']:
        if current_user.role == 'head_nurse':
            patient = Patient.query.get_or_404(patient_id)
        else:
            patient = Patient.query.filter_by(id=patient_id, assigned_nurse_id=current_user.id).first_or_404()
    else:
        return jsonify({'error': 'Not authorized'}), 403
    
    return jsonify(patient.to_dict(include_details=True))

# ==================== VISITS API ====================

@api_bp.route('/patients/<int:patient_id>/visits', methods=['GET'])
@login_required
def get_patient_visits(patient_id):
    """Get visits for a patient"""
    # Verify patient access
    patient = Patient.query.get_or_404(patient_id)
    if current_user.role not in ['admin'] and patient.assigned_doctor_id != current_user.id and current_user.role not in ['head_nurse', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    visits = Visit.query.filter_by(patient_id=patient_id).order_by(Visit.visit_date.desc()).all()
    return jsonify([v.to_dict() for v in visits])

@api_bp.route('/visits', methods=['POST'])
@login_required
def create_visit():
    """Create new visit/vitals entry"""
    if current_user.role not in ['nurse', 'head_nurse', 'doctor', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    data = request.get_json()
    
    visit = Visit(
        visit_id=f'VIS{Visit.query.count() + 1:06d}',
        patient_id=data['patient_id'],
        visit_type=data.get('visit_type', 'Follow-up'),
        department_id=data.get('department_id'),
        doctor_id=data.get('doctor_id', current_user.id),
        bp_systolic=data.get('bp_systolic'),
        bp_diastolic=data.get('bp_diastolic'),
        hr=data.get('hr'),
        spo2=data.get('spo2'),
        temp=data.get('temp'),
        rr=data.get('rr'),
        notes=data.get('notes')
    )
    
    visit.evaluate_clinical_flags()
    
    db.session.add(visit)
    db.session.commit()
    
    return jsonify({'success': True, 'visit': visit.to_dict()}), 201

# ==================== BEDS API ====================

@api_bp.route('/beds', methods=['GET'])
@login_required
def get_beds():
    """Get all beds with status"""
    if current_user.role == 'family':
        return jsonify({'error': 'Not authorized'}), 403
    
    ward_id = request.args.get('ward_id', type=int)
    status = request.args.get('status')
    
    query = Bed.query
    
    if ward_id:
        query = query.filter_by(ward_id=ward_id)
    if status:
        query = query.filter_by(status=status)
    
    beds = query.all()
    return jsonify([b.to_dict() for b in beds])

@api_bp.route('/wards', methods=['GET'])
@login_required
def get_wards():
    """Get all wards with occupancy"""
    if current_user.role == 'family':
        return jsonify({'error': 'Not authorized'}), 403
    
    wards = Ward.query.filter_by(is_active=True).all()
    return jsonify([w.to_dict() for w in wards])

@api_bp.route('/beds/<int:bed_id>/allocate', methods=['POST'])
@login_required
def allocate_bed(bed_id):
    """Allocate bed to patient"""
    if current_user.role not in ['admin', 'head_nurse', 'doctor']:
        return jsonify({'error': 'Not authorized'}), 403
    
    bed = Bed.query.get_or_404(bed_id)
    data = request.get_json()
    patient_id = data.get('patient_id')
    
    if not patient_id:
        return jsonify({'error': 'Patient ID required'}), 400
    
    patient = Patient.query.get_or_404(patient_id)
    
    if bed.status != 'Available':
        return jsonify({'error': 'Bed not available'}), 400
    
    # Free current bed
    if patient.bed:
        patient.bed.discharge()
    
    # Allocate new bed
    bed.occupy(patient.id)
    db.session.commit()
    
    return jsonify({'success': True, 'bed': bed.to_dict()})

@api_bp.route('/beds/<int:bed_id>/release', methods=['POST'])
@login_required
def release_bed(bed_id):
    """Release bed (mark cleaning)"""
    if current_user.role not in ['admin', 'head_nurse', 'doctor']:
        return jsonify({'error': 'Not authorized'}), 403
    
    bed = Bed.query.get_or_404(bed_id)
    
    if bed.status != 'Occupied':
        return jsonify({'error': 'Bed not occupied'}), 400
    
    bed.discharge()
    db.session.commit()
    
    return jsonify({'success': True, 'bed': bed.to_dict()})

# ==================== TASKS API ====================

@api_bp.route('/tasks', methods=['GET'])
@login_required
def get_tasks():
    """Get nursing tasks"""
    if current_user.role not in ['nurse', 'head_nurse', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    completed = request.args.get('completed', 'false').lower() == 'true'
    
    if current_user.role in ['head_nurse', 'admin']:
        query = NursingTask.query
    else:
        query = NursingTask.query.filter_by(assigned_to_id=current_user.id)
    
    query = query.filter_by(completed=completed).order_by(
        case((NursingTask.priority == 'Critical', 0),
             (NursingTask.priority == 'High', 1),
             (NursingTask.priority == 'Moderate', 2), else_=3),
        NursingTask.due_date.asc()
    )
    
    tasks = query.all()
    return jsonify([t.to_dict() for t in tasks])

@api_bp.route('/tasks/<int:task_id>/toggle', methods=['POST'])
@login_required
def toggle_task(task_id):
    """Toggle task completion"""
    if current_user.role not in ['nurse', 'head_nurse', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    task = NursingTask.query.get_or_404(task_id)
    
    if current_user.role not in ['head_nurse', 'admin'] and task.assigned_to_id != current_user.id:
        return jsonify({'error': 'Not authorized'}), 403
    
    task.completed = not task.completed
    task.completed_at = datetime.utcnow() if task.completed else None
    db.session.commit()
    
    return jsonify({'success': True, 'completed': task.completed})

# ==================== MEDICATIONS API ====================

@api_bp.route('/medications', methods=['GET'])
@login_required
def get_medications():
    """Get medications"""
    if current_user.role not in ['nurse', 'head_nurse', 'doctor', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    patient_id = request.args.get('patient_id', type=int)
    status = request.args.get('status', 'Active')
    
    query = Medication.query.filter_by(status=status)
    
    if patient_id:
        query = query.filter_by(patient_id=patient_id)
    elif current_user.role == 'nurse':
        query = query.join(Patient).filter(Patient.assigned_nurse_id == current_user.id)
    elif current_user.role in ['doctor', 'assistant_doctor']:
        query = query.join(Patient).filter(Patient.assigned_doctor_id == current_user.id)
    
    meds = query.order_by(Medication.next_due).all()
    return jsonify([m.to_dict() for m in meds])

@api_bp.route('/medications/<int:med_id>/administer', methods=['POST'])
@login_required
def administer_med(med_id):
    """Mark medication as administered"""
    if current_user.role not in ['nurse', 'head_nurse', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    med = Medication.query.get_or_404(med_id)
    
    if current_user.role not in ['head_nurse', 'admin'] and med.patient.assigned_nurse_id != current_user.id:
        return jsonify({'error': 'Not your patient'}), 403
    
    med.last_given = datetime.utcnow()
    med.last_given_by_id = current_user.id
    
    # Calculate next due
    freq = (med.frequency or '').lower()
    if 'every 4' in freq or 'q4h' in freq:
        med.next_due = med.last_given + timedelta(hours=4)
    elif 'every 6' in freq or 'q6h' in freq:
        med.next_due = med.last_given + timedelta(hours=6)
    elif 'every 8' in freq or 'q8h' in freq:
        med.next_due = med.last_given + timedelta(hours=8)
    elif 'every 12' in freq or 'q12h' in freq:
        med.next_due = med.last_given + timedelta(hours=12)
    elif 'daily' in freq or 'qd' in freq:
        med.next_due = med.last_given + timedelta(days=1)
    elif 'twice' in freq or 'bid' in freq:
        med.next_due = med.last_given + timedelta(hours=12)
    elif 'three times' in freq or 'tid' in freq:
        med.next_due = med.last_given + timedelta(hours=8)
    elif 'four times' in freq or 'qid' in freq:
        med.next_due = med.last_given + timedelta(hours=6)
    
    db.session.commit()
    
    return jsonify({'success': True, 'next_due': med.next_due.isoformat() if med.next_due else None})

# ==================== NOTIFICATIONS API ====================

@api_bp.route('/notifications', methods=['GET'])
@login_required
def get_notifications():
    """Get notifications for current user"""
    unread_only = request.args.get('unread_only', 'false').lower() == 'true'
    limit = request.args.get('limit', 20, type=int)
    
    query = Notification.query.filter(
        or_(Notification.user_id == current_user.id, Notification.user_id.is_(None))
    )
    
    if unread_only:
        query = query.filter_by(is_read=False)
    
    notifications = query.order_by(Notification.created_at.desc()).limit(limit).all()
    return jsonify([n.to_dict() for n in notifications])

@api_bp.route('/notifications/<int:notif_id>/read', methods=['POST'])
@login_required
def mark_notification_read(notif_id):
    """Mark notification as read"""
    notif = Notification.query.get_or_404(notif_id)
    
    if notif.user_id and notif.user_id != current_user.id and current_user.role != 'admin':
        return jsonify({'error': 'Unauthorized'}), 403
    
    notif.is_read = True
    notif.read_at = datetime.utcnow()
    db.session.commit()
    
    return jsonify({'success': True})

@api_bp.route('/notifications/read-all', methods=['POST'])
@login_required
def mark_all_read():
    """Mark all notifications as read"""
    Notification.query.filter(
        or_(Notification.user_id == current_user.id, Notification.user_id.is_(None)),
        Notification.is_read == False
    ).update({'is_read': True, 'read_at': datetime.utcnow()})
    db.session.commit()
    return jsonify({'success': True})

# ==================== CHAT API ====================

@api_bp.route('/chat/messages/<channel>', methods=['GET'])
@login_required
def get_chat_messages(channel):
    """Get chat messages for channel"""
    valid_channels = ['er-triage', 'icu-floor', 'pharmacy-sync', 'general', 'nursing-handover', 'admin-alerts']
    
    if channel not in valid_channels:
        return jsonify({'error': 'Invalid channel'}), 400
    
    since = request.args.get('since')
    limit = request.args.get('limit', 50, type=int)
    
    query = ChatMessage.query.filter_by(channel=channel)
    
    if since:
        try:
            since_dt = datetime.fromisoformat(since)
            query = query.filter(ChatMessage.timestamp > since_dt)
        except:
            pass
    
    messages = query.order_by(ChatMessage.timestamp.desc()).limit(limit).all()
    messages.reverse()
    
    return jsonify([m.to_dict() for m in messages])

@api_bp.route('/chat/messages', methods=['POST'])
@login_required
def send_chat_message():
    """Send chat message"""
    data = request.get_json()
    channel = data.get('channel')
    message = data.get('message', '').strip()
    
    valid_channels = ['er-triage', 'icu-floor', 'pharmacy-sync', 'general', 'nursing-handover', 'admin-alerts']
    
    if channel not in valid_channels:
        return jsonify({'error': 'Invalid channel'}), 400
    
    if not message:
        return jsonify({'error': 'Message cannot be empty'}), 400
    
    msg = ChatMessage(
        msg_id=f'MSG{ChatMessage.query.count() + 1:06d}',
        channel=channel,
        sender_id=current_user.id,
        message=message,
        timestamp=datetime.utcnow()
    )
    
    db.session.add(msg)
    db.session.commit()
    
    return jsonify({'success': True, 'message': msg.to_dict()}), 201

# ==================== KPI / DASHBOARD API ====================

@api_bp.route('/kpis', methods=['GET'])
@login_required
def get_kpis():
    """Get dashboard KPIs"""
    if current_user.role == 'family':
        return jsonify({'error': 'Not authorized'}), 403
    
    total_patients = Patient.query.filter(Patient.status != 'Discharged').count()
    critical_patients = Patient.query.filter_by(severity='Critical', status='Admitted').count()
    total_beds = Bed.query.count()
    available_beds = Bed.query.filter_by(status='Available').count()
    occupied_beds = Bed.query.filter_by(status='Occupied').count()
    cleaning_beds = Bed.query.filter_by(status='Cleaning').count()
    pending_tasks = NursingTask.query.filter_by(completed=False).count()
    pending_approvals = ClinicalNote.query.filter_by(is_approved=False).count()
    active_bottlenecks = BottleneckAlert.query.filter_by(is_resolved=False).count()
    
    return jsonify({
        'total_patients': total_patients,
        'critical_patients': critical_patients,
        'total_beds': total_beds,
        'occupied_beds': occupied_beds,
        'available_beds': available_beds,
        'cleaning_beds': cleaning_beds,
        'bed_occupancy_pct': round(occupied_beds / total_beds * 100, 1) if total_beds > 0 else 0,
        'pending_tasks': pending_tasks,
        'pending_approvals': pending_approvals,
        'active_bottlenecks': active_bottlenecks
    })

@api_bp.route('/ward-occupancy', methods=['GET'])
@login_required
def get_ward_occupancy():
    """Get ward occupancy for charts"""
    wards = Ward.query.filter_by(is_active=True).all()
    return jsonify([{
        'ward': w.name,
        'occupied': w.occupied_count,
        'available': w.available_count,
        'total': w.total_beds,
        'occupancy_rate': w.occupancy_rate
    } for w in wards])

@api_bp.route('/severity-distribution', methods=['GET'])
@login_required
def get_severity_distribution():
    """Get patient severity distribution"""
    dist = db.session.query(
        Patient.severity,
        func.count(Patient.id)
    ).filter(Patient.status != 'Discharged').group_by(Patient.severity).all()
    
    return jsonify([{'severity': s.severity, 'count': s[1]} for s in dist])

@api_bp.route('/clinical-flags', methods=['GET'])
@login_required
def get_clinical_flags():
    """Get clinical flag summary"""
    flags = db.session.query(
        func.sum(case((Visit.flag_hypoxemia == True, 1), else_=0)).label('hypoxemia'),
        func.sum(case((Visit.flag_tachycardia == True, 1), else_=0)).label('tachycardia'),
        func.sum(case((Visit.flag_bradycardia == True, 1), else_=0)).label('bradycardia'),
        func.sum(case((Visit.flag_hypertension == True, 1), else_=0)).label('hypertension'),
        func.sum(case((Visit.flag_hypotension == True, 1), else_=0)).label('hypotension'),
        func.sum(case((Visit.flag_fever == True, 1), else_=0)).label('fever'),
        func.sum(case((Visit.flag_tachypnea == True, 1), else_=0)).label('tachypnea')
    ).join(Patient).filter(Patient.status == 'Admitted').first()
    
    return jsonify({
        'hypoxemia': flags.hypoxemia or 0,
        'tachycardia': flags.tachycardia or 0,
        'bradycardia': flags.bradycardia or 0,
        'hypertension': flags.hypertension or 0,
        'hypotension': flags.hypotension or 0,
        'fever': flags.fever or 0,
        'tachypnea': flags.tachypnea or 0
    })

# ==================== SEARCH API ====================

@api_bp.route('/search/patients', methods=['GET'])
@login_required
def search_patients():
    """Search patients for autocomplete"""
    q = request.args.get('q', '').strip()
    if len(q) < 2:
        return jsonify([])
    
    # Base query based on role
    if current_user.role == 'admin':
        query = Patient.query
    elif current_user.role == 'family':
        query = Patient.query.filter_by(id=current_user.linked_patient_id)
    elif current_user.role in ['doctor', 'assistant_doctor']:
        query = Patient.query.filter_by(assigned_doctor_id=current_user.id)
    elif current_user.role in ['nurse', 'head_nurse']:
        if current_user.role == 'head_nurse':
            query = Patient.query
        else:
            query = Patient.query.filter_by(assigned_nurse_id=current_user.id)
    else:
        return jsonify([])
    
    patients = query.filter(
        or_(
            Patient.name.ilike(f'%{q}%'),
            Patient.patient_id.ilike(f'%{q}%')
        )
    ).limit(10).all()
    
    return jsonify([{
        'id': p.id,
        'patient_id': p.patient_id,
        'name': p.name,
        'severity': p.severity,
        'department': p.department.name if p.department else None,
        'bed': p.bed.bed_number if p.bed else None
    } for p in patients])