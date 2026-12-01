"""
CareFlow AI - Patients Routes
Patient management: list, view, admit, discharge, clinical details
"""

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, or_, desc
from datetime import datetime, timedelta
from app import db
from app.models import Patient, Visit, Billing, Bed, Ward, Department, ClinicalNote, NursingTask, Medication, FamilyUpdate, User, ActivityLog

patients_bp = Blueprint('patients', __name__)

def get_accessible_patients_query():
    """Get patients accessible to current user"""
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
    return Patient.query.filter_by(id=-1)

@patients_bp.route('/')
@login_required
def index():
    """Patient list with search and filters"""
    page = request.args.get('page', 1, type=int)
    per_page = min(request.args.get('per_page', 20, type=int), 100)
    search = request.args.get('search', '').strip()
    severity_filter = request.args.get('severity', '')
    status_filter = request.args.get('status', '')
    department_filter = request.args.get('department', '')
    
    query = get_accessible_patients_query()
    
    if search:
        query = query.filter(or_(
            Patient.name.ilike(f'%{search}%'),
            Patient.patient_id.ilike(f'%{search}%'),
            Patient.diagnosis.ilike(f'%{search}%')
        ))
    
    if severity_filter:
        query = query.filter_by(severity=severity_filter)
    
    if status_filter:
        query = query.filter_by(status=status_filter)
    
    if department_filter:
        query = query.filter_by(department_id=department_filter)
    
    patients = query.order_by(
        case((Patient.severity == 'Critical', 0),
             (Patient.severity == 'Moderate', 1), else_=2),
        Patient.admission_date.desc()
    ).paginate(page=page, per_page=per_page, error_out=False)
    
    # Filter options
    departments = Department.query.filter_by(is_active=True).all()
    severities = ['Critical', 'Moderate', 'Stable']
    statuses = ['Admitted', 'Discharged', 'Transferred', 'Observation']
    
    return render_template('patients/index.html',
        patients=patients,
        search=search,
        severity_filter=severity_filter,
        status_filter=status_filter,
        department_filter=department_filter,
        departments=departments,
        severities=severities,
        statuses=statuses)

@patients_bp.route('/<int:patient_id>')
@login_required
def view(patient_id):
    """Patient detail view"""
    patient = get_accessible_patients_query().get_or_404(patient_id)
    
    # Get related data
    visits = Visit.query.filter_by(patient_id=patient_id).order_by(Visit.visit_date.desc()).limit(20).all()
    billing = Billing.query.filter_by(patient_id=patient_id).order_by(Billing.service_date.desc()).limit(20).all()
    clinical_notes = ClinicalNote.query.filter_by(patient_id=patient_id).order_by(ClinicalNote.timestamp.desc()).all()
    nursing_tasks = NursingTask.query.filter_by(patient_id=patient_id).order_by(NursingTask.created_at.desc()).all()
    medications = Medication.query.filter_by(patient_id=patient_id).order_by(Medication.start_date.desc()).all()
    family_updates = FamilyUpdate.query.filter_by(patient_id=patient_id).order_by(FamilyUpdate.timestamp.desc()).limit(10).all()
    
    # Calculate totals
    total_billed = sum(float(b.total_amount) for b in billing)
    insurance_paid = sum(float(b.insurance_covered) for b in billing)
    patient_paid = sum(float(b.patient_paid) for b in billing)
    
    return render_template('patients/view.html',
        patient=patient,
        visits=visits,
        billing=billing,
        clinical_notes=clinical_notes,
        nursing_tasks=nursing_tasks,
        medications=medications,
        family_updates=family_updates,
        total_billed=total_billed,
        insurance_paid=insurance_paid,
        patient_paid=patient_paid)

@patients_bp.route('/admit', methods=['GET', 'POST'])
@login_required
def admit():
    """Admit new patient"""
    if current_user.role not in ['admin', 'head_nurse', 'doctor', 'assistant_doctor']:
        flash('Not authorized to admit patients', 'error')
        return redirect(url_for('patients.index'))
    
    if request.method == 'POST':
        # Generate patient ID
        last_patient = Patient.query.order_by(Patient.id.desc()).first()
        next_num = (last_patient.id + 1) if last_patient else 1
        patient_id = f'CF-{1000 + next_num}'
        
        # Find available bed
        preferred_ward = request.form.get('preferred_ward')
        bed = None
        if preferred_ward:
            bed = Bed.query.filter_by(ward_id=preferred_ward, status='Available').first()
        if not bed:
            bed = Bed.query.filter_by(status='Available').first()
        
        patient = Patient(
            patient_id=patient_id,
            name=request.form.get('name'),
            age=int(request.form.get('age')),
            gender=request.form.get('gender'),
            phone=request.form.get('phone'),
            emergency_contact=request.form.get('emergency_contact'),
            emergency_phone=request.form.get('emergency_phone'),
            severity=request.form.get('severity'),
            department_id=int(request.form.get('department_id')) if request.form.get('department_id') else None,
            diagnosis=request.form.get('diagnosis'),
            chief_complaint=request.form.get('chief_complaint'),
            symptoms=request.form.getlist('symptoms') if request.form.getlist('symptoms') else None,
            insurance_type=request.form.get('insurance_type'),
            assigned_doctor_id=int(request.form.get('assigned_doctor_id')) if request.form.get('assigned_doctor_id') else None,
            assigned_nurse_id=int(request.form.get('assigned_nurse_id')) if request.form.get('assigned_nurse_id') else None,
            bed_id=bed.id if bed else None,
            allergies=request.form.get('allergies'),
            admission_date=datetime.utcnow(),
            status='Admitted'
        )
        
        if bed:
            bed.occupy(patient.id)
        
        db.session.add(patient)
        db.session.commit()
        
        # Log activity
        log = ActivityLog(
            log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
            actor_id=current_user.id,
            action=f'Admitted new patient {patient.name} ({patient.patient_id})',
            entity_type='patient',
            entity_id=patient.id
        )
        db.session.add(log)
        db.session.commit()
        
        flash(f'Patient {patient.name} admitted successfully as {patient.patient_id}', 'success')
        return redirect(url_for('patients.view', patient_id=patient.id))
    
    # GET - show admit form
    departments = Department.query.filter_by(is_active=True).all()
    wards = Ward.query.filter_by(is_active=True).all()
    doctors = User.query.filter(User.role.in_(['doctor', 'assistant_doctor']), User.status == 'Active').all()
    nurses = User.query.filter(User.role.in_(['nurse', 'head_nurse']), User.status == 'Active').all()
    available_beds = Bed.query.filter_by(status='Available').all()
    severity_options = ['Critical', 'Moderate', 'Stable']
    insurance_options = ['Private', 'Government', 'Self-pay']
    symptom_options = ['Chest Pain', 'Shortness of Breath', 'High Fever', 'Dizziness / Syncope',
                       'Persistent Cough', 'Abdominal Pain', 'Headache / Migraine', 'Hypertension Spike',
                       'Tachycardia', 'Low SpO2', 'Nausea / Vomiting', 'Trauma / Bleeding']
    
    return render_template('patients/admit.html',
        departments=departments,
        wards=wards,
        doctors=doctors,
        nurses=nurses,
        available_beds=available_beds,
        severity_options=severity_options,
        insurance_options=insurance_options,
        symptom_options=symptom_options)

@patients_bp.route('/<int:patient_id>/discharge', methods=['POST'])
@login_required
def discharge(patient_id):
    """Discharge patient"""
    if current_user.role not in ['admin', 'doctor']:
        flash('Only doctors and admins can discharge patients', 'error')
        return redirect(url_for('patients.view', patient_id=patient_id))
    
    patient = get_accessible_patients_query().get_or_404(patient_id)
    
    if patient.status == 'Discharged':
        flash('Patient already discharged', 'warning')
        return redirect(url_for('patients.view', patient_id=patient_id))
    
    patient.status = 'Discharged'
    patient.discharge_date = datetime.utcnow()
    patient.length_of_stay = (patient.discharge_date - patient.admission_date).days
    
    # Free up bed
    if patient.bed:
        patient.bed.discharge()
    
    # Log activity
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'Discharged patient {patient.name} ({patient.patient_id})',
        entity_type='patient',
        entity_id=patient.id
    )
    db.session.add(log)
    db.session.commit()
    
    flash(f'Patient {patient.name} discharged successfully', 'success')
    return redirect(url_for('patients.view', patient_id=patient_id))

@patients_bp.route('/<int:patient_id>/transfer', methods=['POST'])
@login_required
def transfer(patient_id):
    """Transfer patient to different department/ward"""
    if current_user.role not in ['admin', 'head_nurse', 'doctor']:
        flash('Not authorized', 'error')
        return redirect(url_for('patients.view', patient_id=patient_id))
    
    patient = get_accessible_patients_query().get_or_404(patient_id)
    
    new_department_id = request.form.get('department_id')
    new_ward_id = request.form.get('ward_id')
    new_bed_id = request.form.get('bed_id')
    
    if new_department_id:
        patient.department_id = int(new_department_id)
    if new_ward_id:
        # Handle bed transfer
        if patient.bed:
            patient.bed.discharge()
        if new_bed_id:
            new_bed = Bed.query.get(int(new_bed_id))
            if new_bed and new_bed.status == 'Available':
                new_bed.occupy(patient.id)
    
    db.session.commit()
    flash('Patient transferred successfully', 'success')
    return redirect(url_for('patients.view', patient_id=patient_id))

# API endpoints
@patients_bp.route('/api/search')
@login_required
def api_search():
    """Search patients for autocomplete"""
    query = request.args.get('q', '').strip()
    if len(query) < 2:
        return jsonify([])
    
    patients = get_accessible_patients_query().filter(
        or_(
            Patient.name.ilike(f'%{query}%'),
            Patient.patient_id.ilike(f'%{query}%')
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

@patients_bp.route('/api/<int:patient_id>/vitals')
@login_required
def api_vitals(patient_id):
    """Get patient vitals history"""
    patient = get_accessible_patients_query().get_or_404(patient_id)
    visits = Visit.query.filter_by(patient_id=patient_id).order_by(Visit.visit_date).all()
    
    return jsonify([{
        'date': v.visit_date.isoformat(),
        'bp': v.bp,
        'hr': v.hr,
        'spo2': v.spo2,
        'temp': v.temp,
        'rr': v.rr,
        'severity_score': v.vital_severity_score,
        'flags': {
            'hypoxemia': v.flag_hypoxemia,
            'tachycardia': v.flag_tachycardia,
            'hypertension': v.flag_hypertension,
            'fever': v.flag_fever
        }
    } for v in visits])

@patients_bp.route('/api/<int:patient_id>/timeline')
@login_required
def api_timeline(patient_id):
    """Get patient timeline events"""
    patient = get_accessible_patients_query().get_or_404(patient_id)
    
    events = []
    
    # Admission
    events.append({
        'type': 'admission',
        'date': patient.admission_date.isoformat(),
        'title': 'Admitted',
        'details': f'{patient.department.name if patient.department else "Unknown"} - {patient.severity}',
        'icon': 'user-plus'
    })
    
    # Visits
    for v in patient.visits:
        events.append({
            'type': 'visit',
            'date': v.visit_date.isoformat(),
            'title': f'{v.visit_type} Visit',
            'details': v.chief_complaint or v.notes,
            'icon': 'stethoscope'
        })
    
    # Clinical notes
    for n in patient.clinical_notes:
        events.append({
            'type': 'clinical_note',
            'date': n.timestamp.isoformat(),
            'title': 'Clinical Note' + (' (Approved)' if n.is_approved else ' (Draft)'),
            'details': n.ai_diagnosis or n.raw_text[:100] if n.raw_text else 'AI Analysis',
            'icon': 'file-medical'
        })
    
    # Sort by date
    events.sort(key=lambda x: x['date'], reverse=True)
    
    return jsonify(events)