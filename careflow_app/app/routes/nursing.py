"""
CareFlow AI - Nursing Routes
Task management, vitals tracking, medication administration, handovers
"""

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, case, or_
from datetime import datetime, timedelta
from app import db
from app.models import (Patient, NursingTask, Medication, HandoverNote, Visit, 
                         User, ActivityLog, VitalSigns)

nursing_bp = Blueprint('nursing', __name__)

@nursing_bp.route('/')
@login_required
def index():
    """Nursing dashboard - tasks, patients, medications"""
    if current_user.role not in ['nurse', 'head_nurse', 'admin']:
        return redirect(url_for('dashboard.index'))
    
    # My assigned tasks
    my_tasks = NursingTask.query.filter_by(
        assigned_to_id=current_user.id
    ).order_by(
        case((NursingTask.priority == 'Critical', 0),
             (NursingTask.priority == 'High', 1),
             (NursingTask.priority == 'Moderate', 2), else_=3),
        NursingTask.due_date.asc()
    ).all()
    
    # Overdue tasks
    overdue_tasks = [t for t in my_tasks if not t.completed and t.due_date and t.due_date < datetime.utcnow()]
    
    # My patients
    if current_user.role == 'head_nurse':
        my_patients = Patient.query.filter(Patient.status == 'Admitted').all()
    else:
        my_patients = Patient.query.filter_by(assigned_nurse_id=current_user.id, status='Admitted').all()
    
    # Upcoming medications
    upcoming_meds = Medication.query.join(Patient).filter(
        or_(
            Patient.assigned_nurse_id == current_user.id,
            current_user.role == 'head_nurse'
        ),
        Medication.status == 'Active'
    ).order_by(Medication.next_due).limit(20).all()
    
    # Recent handovers
    recent_handovers = HandoverNote.query.order_by(HandoverNote.timestamp.desc()).limit(10).all()
    
    return render_template('nursing/index.html',
        my_tasks=my_tasks,
        overdue_tasks=overdue_tasks,
        my_patients=my_patients,
        upcoming_meds=upcoming_meds,
        recent_handovers=recent_handovers)

@nursing_bp.route('/tasks')
@login_required
def tasks():
    """Task management page"""
    page = request.args.get('page', 1, type=int)
    status_filter = request.args.get('status', 'pending')  # pending, completed, all
    priority_filter = request.args.get('priority', '')
    
    query = NursingTask.query
    
    if current_user.role != 'head_nurse' and current_user.role != 'admin':
        query = query.filter_by(assigned_to_id=current_user.id)
    
    if status_filter == 'pending':
        query = query.filter_by(completed=False)
    elif status_filter == 'completed':
        query = query.filter_by(completed=True)
    
    if priority_filter:
        query = query.filter_by(priority=priority_filter)
    
    tasks = query.order_by(
        case((NursingTask.priority == 'Critical', 0),
             (NursingTask.priority == 'High', 1),
             (NursingTask.priority == 'Moderate', 2), else_=3),
        NursingTask.due_date.asc()
    ).paginate(page=page, per_page=25, error_out=False)
    
    return render_template('nursing/tasks.html',
        tasks=tasks,
        status_filter=status_filter,
        priority_filter=priority_filter)

@nursing_bp.route('/tasks/<int:task_id>/toggle', methods=['POST'])
@login_required
def toggle_task(task_id):
    """Toggle task completion"""
    task = NursingTask.query.get_or_404(task_id)
    
    # Check authorization
    if current_user.role not in ['head_nurse', 'admin'] and task.assigned_to_id != current_user.id:
        return jsonify({'error': 'Not authorized'}), 403
    
    task.completed = not task.completed
    if task.completed:
        task.completed_at = datetime.utcnow()
    else:
        task.completed_at = None
    
    # Log activity
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'{"Completed" if task.completed else "Reopened"} task: {task.title}',
        entity_type='task',
        entity_id=task.id
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'completed': task.completed,
        'completed_at': task.completed_at.isoformat() if task.completed_at else None
    })

@nursing_bp.route('/tasks/new', methods=['GET', 'POST'])
@login_required
def new_task():
    """Create new nursing task"""
    if current_user.role not in ['head_nurse', 'admin']:
        flash('Only head nurse and admin can create tasks', 'error')
        return redirect(url_for('nursing.tasks'))
    
    if request.method == 'POST':
        task = NursingTask(
            task_id=f'TASK{NursingTask.query.count() + 1:06d}',
            patient_id=int(request.form.get('patient_id')),
            assigned_to_id=int(request.form.get('assigned_to_id')),
            title=request.form.get('title'),
            description=request.form.get('description'),
            priority=request.form.get('priority', 'Routine'),
            due_date=datetime.fromisoformat(request.form.get('due_date')) if request.form.get('due_date') else None
        )
        
        db.session.add(task)
        db.session.commit()
        
        flash('Task created successfully', 'success')
        return redirect(url_for('nursing.tasks'))
    
    patients = Patient.query.filter_by(status='Admitted').all()
    nurses = User.query.filter(User.role.in_(['nurse', 'head_nurse']), User.status == 'Active').all()
    priorities = ['Critical', 'High', 'Moderate', 'Routine']
    
    return render_template('nursing/new_task.html',
        patients=patients,
        nurses=nurses,
        priorities=priorities)

@nursing_bp.route('/vitals')
@login_required
def vitals():
    """Patient vitals monitoring"""
    if current_user.role == 'head_nurse':
        patients = Patient.query.filter_by(status='Admitted').all()
    else:
        patients = Patient.query.filter_by(assigned_nurse_id=current_user.id, status='Admitted').all()
    
    return render_template('nursing/vitals.html', patients=patients)

@nursing_bp.route('/vitals/update/<int:patient_id>', methods=['POST'])
@login_required
def update_vitals(patient_id):
    """Update patient vitals"""
    if current_user.role not in ['nurse', 'head_nurse', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    patient = Patient.query.get_or_404(patient_id)
    
    # Check authorization
    if current_user.role not in ['head_nurse', 'admin'] and patient.assigned_nurse_id != current_user.id:
        return jsonify({'error': 'Not your patient'}), 403
    
    visit = Visit(
        visit_id=f'VIS{Visit.query.count() + 1:06d}',
        patient_id=patient_id,
        visit_type='Follow-up',
        department_id=patient.department_id,
        doctor_id=patient.assigned_doctor_id,
        bp_systolic=int(request.form.get('bp_systolic')) if request.form.get('bp_systolic') else None,
        bp_diastolic=int(request.form.get('bp_diastolic')) if request.form.get('bp_diastolic') else None,
        hr=int(request.form.get('hr')) if request.form.get('hr') else None,
        spo2=int(request.form.get('spo2')) if request.form.get('spo2') else None,
        temp=float(request.form.get('temp')) if request.form.get('temp') else None,
        rr=int(request.form.get('rr')) if request.form.get('rr') else None,
        notes=request.form.get('notes')
    )
    
    visit.evaluate_clinical_flags()
    
    db.session.add(visit)
    db.session.commit()
    
    # Log activity
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'Updated vitals for patient {patient.name} ({patient.patient_id})',
        entity_type='vitals',
        entity_id=visit.id
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'vitals': visit.to_dict(),
        'clinical_flags': {
            'hypoxemia': visit.flag_hypoxemia,
            'tachycardia': visit.flag_tachycardia,
            'hypertension': visit.flag_hypertension,
            'fever': visit.flag_fever
        }
    })

@nursing_bp.route('/medications')
@login_required
def medications():
    """Medication administration schedule"""
    if current_user.role == 'head_nurse':
        meds = Medication.query.join(Patient).filter(
            Medication.status == 'Active'
        ).order_by(Medication.next_due).all()
    else:
        meds = Medication.query.join(Patient).filter(
            Patient.assigned_nurse_id == current_user.id,
            Medication.status == 'Active'
        ).order_by(Medication.next_due).all()
    
    # Group by due status
    now = datetime.utcnow()
    overdue = [m for m in meds if m.next_due and m.next_due < now]
    due_soon = [m for m in meds if m.next_due and now <= m.next_due <= now + timedelta(hours=4)]
    upcoming = [m for m in meds if m.next_due and m.next_due > now + timedelta(hours=4)]
    no_schedule = [m for m in meds if not m.next_due]
    
    return render_template('nursing/medications.html',
        overdue=overdue,
        due_soon=due_soon,
        upcoming=upcoming,
        no_schedule=no_schedule)

@nursing_bp.route('/medications/<int:med_id>/administer', methods=['POST'])
@login_required
def administer_medication(med_id):
    """Mark medication as administered"""
    if current_user.role not in ['nurse', 'head_nurse', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    med = Medication.query.get_or_404(med_id)
    
    # Check authorization
    if current_user.role not in ['head_nurse', 'admin'] and med.patient.assigned_nurse_id != current_user.id:
        return jsonify({'error': 'Not your patient'}), 403
    
    med.last_given = datetime.utcnow()
    med.last_given_by_id = current_user.id
    
    # Calculate next due based on frequency
    if med.frequency:
        freq_lower = med.frequency.lower()
        if 'every 4 hours' in freq_lower or 'q4h' in freq_lower:
            med.next_due = med.last_given + timedelta(hours=4)
        elif 'every 6 hours' in freq_lower or 'q6h' in freq_lower:
            med.next_due = med.last_given + timedelta(hours=6)
        elif 'every 8 hours' in freq_lower or 'q8h' in freq_lower:
            med.next_due = med.last_given + timedelta(hours=8)
        elif 'every 12 hours' in freq_lower or 'q12h' in freq_lower:
            med.next_due = med.last_given + timedelta(hours=12)
        elif 'daily' in freq_lower or 'once daily' in freq_lower or 'qd' in freq_lower:
            med.next_due = med.last_given + timedelta(days=1)
        elif 'twice daily' in freq_lower or 'bid' in freq_lower:
            med.next_due = med.last_given + timedelta(hours=12)
        elif 'three times' in freq_lower or 'tid' in freq_lower:
            med.next_due = med.last_given + timedelta(hours=8)
        elif 'four times' in freq_lower or 'qid' in freq_lower:
            med.next_due = med.last_given + timedelta(hours=6)
    
    db.session.commit()
    
    # Log activity
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'Administered {med.name} to patient {med.patient.name}',
        entity_type='medication',
        entity_id=med.id
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({
        'success': True,
        'last_given': med.last_given.isoformat(),
        'next_due': med.next_due.isoformat() if med.next_due else None
    })

@nursing_bp.route('/handovers')
@login_required
def handovers():
    """Shift handover notes"""
    page = request.args.get('page', 1, type=int)
    
    if current_user.role == 'head_nurse' or current_user.role == 'admin':
        handovers = HandoverNote.query
    else:
        handovers = HandoverNote.query.filter_by(author_id=current_user.id)
    
    handovers = handovers.order_by(HandoverNote.timestamp.desc()).paginate(page=page, per_page=20, error_out=False)
    
    return render_template('nursing/handovers.html', handovers=handovers)

@nursing_bp.route('/handovers/new', methods=['GET', 'POST'])
@login_required
def new_handover():
    """Create new handover note"""
    if request.method == 'POST':
        handover = HandoverNote(
            note_id=f'HO{HandoverNote.query.count() + 1:06d}',
            author_id=current_user.id,
            shift=request.form.get('shift'),
            note=request.form.get('note'),
            patient_id=int(request.form.get('patient_id')) if request.form.get('patient_id') else None,
            is_critical=bool(request.form.get('is_critical'))
        )
        
        db.session.add(handover)
        db.session.commit()
        
        flash('Handover note posted', 'success')
        return redirect(url_for('nursing.handovers'))
    
    patients = Patient.query.filter_by(status='Admitted').all()
    shifts = ['Morning', 'Evening', 'Night']
    
    return render_template('nursing/new_handover.html', patients=patients, shifts=shifts)

# API endpoints
@nursing_bp.route('/api/tasks')
@login_required
def api_tasks():
    """Get tasks for current nurse"""
    if current_user.role == 'head_nurse' or current_user.role == 'admin':
        tasks = NursingTask.query.filter_by(completed=False)
    else:
        tasks = NursingTask.query.filter_by(assigned_to_id=current_user.id, completed=False)
    
    tasks = tasks.order_by(
        case((NursingTask.priority == 'Critical', 0),
             (NursingTask.priority == 'High', 1),
             (NursingTask.priority == 'Moderate', 2), else_=3),
        NursingTask.due_date.asc()
    ).all()
    
    return jsonify([{
        'id': t.id,
        'task_id': t.task_id,
        'patient': t.patient.name if t.patient else None,
        'title': t.title,
        'priority': t.priority,
        'due_date': t.due_date.isoformat() if t.due_date else None,
        'overdue': t.due_date and t.due_date < datetime.utcnow() and not t.completed
    } for t in tasks])

@nursing_bp.route('/api/medications-due')
@login_required
def api_medications_due():
    """Get medications due soon"""
    now = datetime.utcnow()
    
    if current_user.role == 'head_nurse' or current_user.role == 'admin':
        meds = Medication.query.join(Patient).filter(
            Medication.status == 'Active'
        ).all()
    else:
        meds = Medication.query.join(Patient).filter(
            Patient.assigned_nurse_id == current_user.id,
            Medication.status == 'Active'
        ).all()
    
    due = [m for m in meds if m.next_due and m.next_due <= now + timedelta(hours=2)]
    
    return jsonify([{
        'id': m.id,
        'patient': m.patient.name,
        'patient_id': m.patient.patient_id,
        'medication': m.name,
        'dosage': m.dosage,
        'route': m.route,
        'next_due': m.next_due.isoformat(),
        'overdue': m.next_due < now if m.next_due else False
    } for m in due])

@nursing_bp.route('/api/patient-vitals/<int:patient_id>')
@login_required
def api_patient_vitals(patient_id):
    """Get latest vitals for a patient"""
    patient = Patient.query.get_or_404(patient_id)
    latest_visit = Visit.query.filter_by(patient_id=patient_id).order_by(Visit.visit_date.desc()).first()
    
    if latest_visit:
        return jsonify(latest_visit.to_dict())
    return jsonify({'error': 'No vitals recorded'}), 404