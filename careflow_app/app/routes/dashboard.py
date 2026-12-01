"""
CareFlow AI - Dashboard Routes
Role-based dashboards with KPIs and analytics
"""

from flask import Blueprint, render_template, request, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, case, and_, or_
from datetime import datetime, timedelta, date
from app import db
from app.models import (Patient, Visit, Billing, Bed, Ward, Department, 
                         NursingTask, ClinicalNote, BottleneckAlert, 
                         Notification, ChatMessage, ActivityLog, User,
                         FamilyUpdate, HandoverNote, Medication, Service)

dashboard_bp = Blueprint('dashboard', __name__)

def get_user_patients_query():
    """Get base query for patients accessible to current user"""
    if current_user.role == 'admin':
        return Patient.query
    elif current_user.role == 'family':
        return Patient.query.filter_by(id=current_user.linked_patient_id)
    elif current_user.role in ['doctor', 'assistant_doctor']:
        return Patient.query.filter_by(assigned_doctor_id=current_user.id)
    elif current_user.role in ['nurse', 'head_nurse']:
        if current_user.role == 'head_nurse':
            return Patient.query
        return Patient.query.filter_by(assigned_nurse_id=current_user.id)
    return Patient.query.filter_by(id=-1)  # No access

@dashboard_bp.route('/')
@login_required
def index():
    """Main dashboard - role-specific"""
    if current_user.role == 'family':
        return redirect(url_for('dashboard.family_portal'))
    elif current_user.role == 'admin':
        return redirect(url_for('dashboard.admin'))
    elif current_user.role == 'head_nurse':
        return redirect(url_for('dashboard.head_nurse'))
    elif current_user.role == 'doctor':
        return redirect(url_for('dashboard.doctor'))
    elif current_user.role == 'assistant_doctor':
        return redirect(url_for('dashboard.assistant_doctor'))
    elif current_user.role == 'nurse':
        return redirect(url_for('dashboard.nurse'))
    return render_template('dashboard/index.html')

@dashboard_bp.route('/admin')
@login_required
def admin():
    """Admin/Hospital Head Dashboard"""
    if current_user.role not in ['admin', 'head_nurse']:
        return redirect(url_for('dashboard.index'))
    
    # KPIs
    total_patients = Patient.query.filter(Patient.status != 'Discharged').count()
    total_beds = Bed.query.count()
    occupied_beds = Bed.query.filter_by(status='Occupied').count()
    available_beds = Bed.query.filter_by(status='Available').count()
    cleaning_beds = Bed.query.filter_by(status='Cleaning').count()
    critical_patients = Patient.query.filter_by(severity='Critical', status='Admitted').count()
    
    # Pending tasks
    pending_nursing = NursingTask.query.filter_by(completed=False).count()
    pending_approvals = ClinicalNote.query.filter_by(is_approved=False).count()
    
    # Staff on duty
    staff_on_duty = User.query.filter(User.status == 'Active', User.role != 'family').count()
    
    # Ward utilization
    wards = Ward.query.filter_by(is_active=True).all()
    ward_data = []
    for ward in wards:
        ward_data.append({
            'name': ward.name,
            'total': ward.total_beds,
            'occupied': ward.occupied_count,
            'available': ward.available_count,
            'occupancy_rate': ward.occupancy_rate
        })
    
    # Recent activity
    recent_activity = ActivityLog.query.order_by(ActivityLog.timestamp.desc()).limit(10).all()
    
    # Bottleneck alerts
    active_bottlenecks = BottleneckAlert.query.filter_by(is_resolved=False).order_by(
        case((BottleneckAlert.severity == 'High', 0), 
             (BottleneckAlert.severity == 'Medium', 1), else_=2),
        BottleneckAlert.created_at.desc()
    ).limit(5).all()
    
    # Monthly trends (last 6 months)
    six_months_ago = datetime.utcnow() - timedelta(days=180)
    monthly_admissions = db.session.query(
        func.date_trunc('month', Patient.admission_date).label('month'),
        func.count(Patient.id).label('count')
    ).filter(Patient.admission_date >= six_months_ago).group_by('month').order_by('month').all()
    
    monthly_data = [{'month': m.month.strftime('%b %Y'), 'count': m.count} for m in monthly_admissions]
    
    # Revenue by department
    dept_revenue = db.session.query(
        Department.name,
        func.sum(Billing.total_amount).label('revenue')
    ).join(Billing, Billing.patient_id == Patient.id
    ).join(Patient, Patient.department_id == Department.id
    ).group_by(Department.name).all()
    
    dept_revenue_data = [{'dept': d.name, 'revenue': float(d.revenue or 0)} for d in dept_revenue]
    
    return render_template('dashboard/admin.html',
        total_patients=total_patients,
        total_beds=total_beds,
        occupied_beds=occupied_beds,
        available_beds=available_beds,
        cleaning_beds=cleaning_beds,
        critical_patients=critical_patients,
        pending_nursing=pending_nursing,
        pending_approvals=pending_approvals,
        staff_on_duty=staff_on_duty,
        wards=ward_data,
        recent_activity=recent_activity,
        bottlenecks=active_bottlenecks,
        monthly_admissions=monthly_data,
        dept_revenue=dept_revenue_data)

@dashboard_bp.route('/head_nurse')
@login_required
def head_nurse():
    """Head Nurse Dashboard"""
    if current_user.role not in ['head_nurse', 'admin']:
        return redirect(url_for('dashboard.index'))
    
    # Nursing metrics
    pending_tasks = NursingTask.query.filter_by(completed=False).order_by(
        case((NursingTask.priority == 'Critical', 0),
             (NursingTask.priority == 'High', 1),
             (NursingTask.priority == 'Moderate', 2), else_=3),
        NursingTask.due_date.asc()
    ).limit(20).all()
    
    # Critical patients needing attention
    critical_patients = Patient.query.filter_by(severity='Critical', status='Admitted').all()
    
    # Upcoming medication schedules
    upcoming_meds = Medication.query.filter(
        Medication.status == 'Active',
        Medication.next_due <= datetime.utcnow() + timedelta(hours=4)
    ).order_by(Medication.next_due).limit(15).all()
    
    # Recent handover notes
    recent_handovers = HandoverNote.query.order_by(HandoverNote.timestamp.desc()).limit(10).all()
    
    # Bed status overview
    wards = Ward.query.filter_by(is_active=True).all()
    
    return render_template('dashboard/head_nurse.html',
        pending_tasks=pending_tasks,
        critical_patients=critical_patients,
        upcoming_meds=upcoming_meds,
        recent_handovers=recent_handovers,
        wards=wards)

@dashboard_bp.route('/nurse')
@login_required
def nurse():
    """Staff Nurse Dashboard"""
    if current_user.role not in ['nurse', 'head_nurse', 'admin']:
        return redirect(url_for('dashboard.index'))
    
    # My assigned tasks
    my_tasks = NursingTask.query.filter_by(
        assigned_to_id=current_user.id,
        completed=False
    ).order_by(
        case((NursingTask.priority == 'Critical', 0),
             (NursingTask.priority == 'High', 1),
             (NursingTask.priority == 'Moderate', 2), else_=3),
        NursingTask.due_date.asc()
    ).all()
    
    # My patients
    my_patients = get_user_patients_query().filter(Patient.status == 'Admitted').all()
    
    # Medications to administer
    my_meds = Medication.query.join(Patient).filter(
        Patient.assigned_nurse_id == current_user.id,
        Medication.status == 'Active'
    ).order_by(Medication.next_due).limit(20).all()
    
    # Recent handover notes from my shift
    recent_handovers = HandoverNote.query.filter_by(
        author_id=current_user.id
    ).order_by(HandoverNote.timestamp.desc()).limit(5).all()
    
    return render_template('dashboard/nurse.html',
        my_tasks=my_tasks,
        my_patients=my_patients,
        my_meds=my_meds,
        recent_handovers=recent_handovers)

@dashboard_bp.route('/doctor')
@login_required
def doctor():
    """Attending Doctor Dashboard"""
    if current_user.role not in ['doctor', 'admin']:
        return redirect(url_for('dashboard.index'))
    
    # My patients
    my_patients = Patient.query.filter_by(
        assigned_doctor_id=current_user.id,
        status='Admitted'
    ).order_by(
        case((Patient.severity == 'Critical', 0),
             (Patient.severity == 'Moderate', 1), else_=2)
    ).all()
    
    # Pending AI notes for approval
    pending_approvals = ClinicalNote.query.filter_by(
        is_approved=False
    ).join(Patient).filter(
        Patient.assigned_doctor_id == current_user.id
    ).order_by(ClinicalNote.timestamp.desc()).all()
    
    # My drafted notes
    my_drafts = ClinicalNote.query.filter_by(
        author_id=current_user.id,
        is_approved=False
    ).order_by(ClinicalNote.timestamp.desc()).limit(10).all()
    
    # Recent activity
    recent_activity = ActivityLog.query.filter_by(
        actor_id=current_user.id
    ).order_by(ActivityLog.timestamp.desc()).limit(10).all()
    
    return render_template('dashboard/doctor.html',
        my_patients=my_patients,
        pending_approvals=pending_approvals,
        my_drafts=my_drafts,
        recent_activity=recent_activity)

@dashboard_bp.route('/assistant_doctor')
@login_required
def assistant_doctor():
    """Assistant Doctor Dashboard"""
    if current_user.role not in ['assistant_doctor', 'doctor', 'admin']:
        return redirect(url_for('dashboard.index'))
    
    # Assigned patients (shared with attending)
    my_patients = get_user_patients_query().filter(Patient.status == 'Admitted').all()
    
    # My drafted notes
    my_drafts = ClinicalNote.query.filter_by(
        author_id=current_user.id
    ).order_by(ClinicalNote.timestamp.desc()).all()
    
    # Patients needing AI analysis
    patients_needing_analysis = Patient.query.filter(
        Patient.status == 'Admitted',
        ~Patient.clinical_notes.any()
    ).limit(10).all()
    
    return render_template('dashboard/assistant_doctor.html',
        my_patients=my_patients,
        my_drafts=my_drafts,
        patients_needing_analysis=patients_needing_analysis)

@dashboard_bp.route('/family')
@login_required
def family_portal():
    """Family Member Portal"""
    if current_user.role != 'family':
        return redirect(url_for('dashboard.index'))
    
    if not current_user.linked_patient_id:
        return render_template('dashboard/family_no_patient.html')
    
    patient = Patient.query.get_or_404(current_user.linked_patient_id)
    
    # Get approved family updates
    updates = FamilyUpdate.query.filter_by(
        patient_id=patient.id
    ).order_by(FamilyUpdate.timestamp.desc()).all()
    
    # Get approved clinical notes (sanitized)
    approved_notes = ClinicalNote.query.filter_by(
        patient_id=patient.id,
        is_approved=True,
        share_with_family=True
    ).order_by(ClinicalNote.timestamp.desc()).all()
    
    return render_template('dashboard/family.html',
        patient=patient,
        updates=updates,
        approved_notes=approved_notes)

# API endpoints for dashboard widgets
@dashboard_bp.route('/api/kpis')
@login_required
def api_kpis():
    """JSON endpoint for dashboard KPIs"""
    if current_user.role == 'family':
        return jsonify({'error': 'Not authorized'}), 403
    
    total_patients = Patient.query.filter(Patient.status != 'Discharged').count()
    critical_count = Patient.query.filter_by(severity='Critical', status='Admitted').count()
    available_beds = Bed.query.filter_by(status='Available').count()
    total_beds = Bed.query.count()
    pending_tasks = NursingTask.query.filter_by(completed=False).count()
    
    return jsonify({
        'total_patients': total_patients,
        'critical_patients': critical_count,
        'available_beds': available_beds,
        'total_beds': total_beds,
        'bed_occupancy_pct': round((total_beds - available_beds) / total_beds * 100, 1) if total_beds > 0 else 0,
        'pending_tasks': pending_tasks
    })

@dashboard_bp.route('/api/ward-occupancy')
@login_required
def api_ward_occupancy():
    """JSON endpoint for ward occupancy chart"""
    wards = Ward.query.filter_by(is_active=True).all()
    data = [{
        'name': ward.name,
        'occupied': ward.occupied_count,
        'available': ward.available_count,
        'total': ward.total_beds,
        'occupancy_rate': ward.occupancy_rate
    } for ward in wards]
    return jsonify(data)

@dashboard_bp.route('/api/severity-distribution')
@login_required
def api_severity_distribution():
    """JSON endpoint for severity distribution"""
    dist = db.session.query(
        Patient.severity,
        func.count(Patient.id)
    ).filter(Patient.status != 'Discharged').group_by(Patient.severity).all()
    
    data = [{'severity': s.severity, 'count': s[1]} for s in dist]
    return jsonify(data)

@dashboard_bp.route('/api/monthly-trends')
@login_required
def api_monthly_trends():
    """JSON endpoint for monthly admission trends"""
    six_months_ago = datetime.utcnow() - timedelta(days=180)
    trends = db.session.query(
        func.date_trunc('month', Patient.admission_date).label('month'),
        func.count(Patient.id).label('admissions'),
        func.sum(case((Patient.severity == 'Critical', 1), else_=0)).label('critical')
    ).filter(Patient.admission_date >= six_months_ago).group_by('month').order_by('month').all()
    
    data = [{
        'month': t.month.strftime('%b %Y'),
        'admissions': t.admissions,
        'critical': t.critical or 0
    } for t in trends]
    return jsonify(data)

@dashboard_bp.route('/notifications')
@login_required
def notifications():
    """Notifications page"""
    if current_user.role == 'family':
        user_notifs = Notification.query.filter(
            or_(Notification.user_id == current_user.id, Notification.user_id.is_(None))
        ).order_by(Notification.created_at.desc()).limit(50).all()
    else:
        user_notifs = Notification.query.filter(
            or_(Notification.user_id == current_user.id, Notification.user_id.is_(None))
        ).order_by(Notification.created_at.desc()).limit(50).all()
    
    return render_template('dashboard/notifications.html', notifications=user_notifs)

@dashboard_bp.route('/notifications/<int:notif_id>/read', methods=['POST'])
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

@dashboard_bp.route('/notifications/read-all', methods=['POST'])
@login_required
def mark_all_read():
    """Mark all notifications as read"""
    Notification.query.filter(
        or_(Notification.user_id == current_user.id, Notification.user_id.is_(None)),
        Notification.is_read == False
    ).update({'is_read': True, 'read_at': datetime.utcnow()})
    db.session.commit()
    return jsonify({'success': True})