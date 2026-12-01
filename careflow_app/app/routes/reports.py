"""
CareFlow AI - Reports & Analytics Routes
BI dashboards, analytics, data exports
"""

from flask import Blueprint, render_template, request, jsonify, send_file, make_response
from flask_login import login_required, current_user
from sqlalchemy import func, case, extract, and_, or_
from datetime import datetime, timedelta, date
from app import db
from app.models import (Patient, Visit, Billing, Bed, Ward, Department, 
                         ClinicalNote, NursingTask, BottleneckAlert, 
                         ActivityLog, User, Medication, FamilyUpdate, Service)
import csv
import io
import json

reports_bp = Blueprint('reports', __name__)

@reports_bp.route('/')
@login_required
def index():
    """Reports dashboard"""
    if current_user.role not in ['admin', 'head_nurse', 'doctor']:
        flash('Access restricted', 'error')
        return redirect(url_for('dashboard.index'))
    
    return render_template('reports/index.html')

@reports_bp.route('/operations')
@login_required
def operations_report():
    """Hospital operations report"""
    if current_user.role not in ['admin', 'head_nurse']:
        flash('Not authorized', 'error')
        return redirect(url_for('reports.index'))
    
    # Date range
    days = request.args.get('days', 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)
    
    # Admissions by department
    dept_admissions = db.session.query(
        Department.name,
        func.count(Patient.id).label('admissions'),
        func.avg(Patient.length_of_stay).label('avg_los'),
        func.sum(case((Patient.severity == 'Critical', 1), else_=0)).label('critical_count')
    ).join(Patient, Patient.department_id == Department.id).filter(
        Patient.admission_date >= start_date
    ).group_by(Department.name).all()
    
    # Bed occupancy by ward
    ward_occupancy = db.session.query(
        Ward.name,
        Ward.ward_type,
        func.count(Bed.id).label('total_beds'),
        func.sum(case((Bed.status == 'Occupied', 1), else_=0)).label('occupied'),
        func.sum(case((Bed.status == 'Available', 1), else_=0)).label('available')
    ).join(Bed, Bed.ward_id == Ward.id).group_by(Ward.id).all()
    
    # Staff workload
    staff_workload = db.session.query(
        User.name,
        User.role,
        func.count(Patient.id).label('patient_count')
    ).join(Patient, Patient.assigned_doctor_id == User.id).filter(
        Patient.status == 'Admitted'
    ).group_by(User.id).all()
    
    # Nursing task completion
    task_stats = db.session.query(
        NursingTask.priority,
        func.count(NursingTask.id).label('total'),
        func.sum(case((NursingTask.completed == True, 1), else_=0)).label('completed')
    ).group_by(NursingTask.priority).all()
    
    return render_template('reports/operations.html',
        days=days,
        start_date=start_date,
        dept_admissions=dept_admissions,
        ward_occupancy=ward_occupancy,
        staff_workload=staff_workload,
        task_stats=task_stats)

@reports_bp.route('/clinical')
@login_required
def clinical_report():
    """Clinical outcomes report"""
    if current_user.role not in ['admin', 'doctor']:
        flash('Not authorized', 'error')
        return redirect(url_for('reports.index'))
    
    days = request.args.get('days', 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)
    
    # Severity distribution
    severity_dist = db.session.query(
        Patient.severity,
        func.count(Patient.id)
    ).filter(Patient.admission_date >= start_date).group_by(Patient.severity).all()
    
    # Readmission rates by severity
    readmission_rates = db.session.query(
        Patient.severity,
        func.count(Patient.id).label('total'),
        func.sum(case((Patient.readmitted_30d == True, 1), else_=0)).label('readmissions')
    ).filter(Patient.admission_date >= start_date).group_by(Patient.severity).all()
    
    # Diagnosis frequency
    diagnosis_freq = db.session.query(
        Patient.diagnosis,
        func.count(Patient.id)
    ).filter(Patient.admission_date >= start_date, Patient.diagnosis.isnot(None)).group_by(Patient.diagnosis).order_by(func.count(Patient.id).desc()).limit(20).all()
    
    # Clinical flags from visits
    flag_stats = db.session.query(
        func.sum(case((Visit.flag_hypoxemia == True, 1), else_=0)).label('hypoxemia'),
        func.sum(case((Visit.flag_tachycardia == True, 1), else_=0)).label('tachycardia'),
        func.sum(case((Visit.flag_hypertension == True, 1), else_=0)).label('hypertension'),
        func.sum(case((Visit.flag_fever == True, 1), else_=0)).label('fever'),
        func.sum(case((Visit.flag_tachypnea == True, 1), else_=0)).label('tachypnea')
    ).join(Patient).filter(Visit.visit_date >= start_date).first()
    
    # Average LOS by severity
    los_by_severity = db.session.query(
        Patient.severity,
        func.avg(Patient.length_of_stay).label('avg_los')
    ).filter(Patient.admission_date >= start_date).group_by(Patient.severity).all()
    
    # Approved AI notes
    approved_notes = ClinicalNote.query.filter_by(is_approved=True).filter(
        ClinicalNote.approved_at >= start_date
    ).count()
    
    return render_template('reports/clinical.html',
        days=days,
        severity_dist=severity_dist,
        readmission_rates=readmission_rates,
        diagnosis_freq=diagnosis_freq,
        flag_stats=flag_stats,
        los_by_severity=los_by_severity,
        approved_notes=approved_notes)

@reports_bp.route('/financial')
@login_required
def financial_report():
    """Financial/revenue report"""
    if current_user.role != 'admin':
        flash('Not authorized', 'error')
        return redirect(url_for('reports.index'))
    
    days = request.args.get('days', 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)
    
    # Revenue by department
    dept_revenue = db.session.query(
        Department.name,
        func.sum(Billing.total_amount).label('total_billed'),
        func.sum(Billing.insurance_covered).label('insurance_revenue'),
        func.sum(Billing.patient_paid).label('patient_revenue'),
        func.count(Billing.id).label('transactions')
    ).join(Billing, Billing.patient_id == Patient.id
    ).join(Patient, Patient.department_id == Department.id).filter(
        Billing.service_date >= start_date
    ).group_by(Department.name).all()
    
    # Revenue by service
    service_revenue = db.session.query(
        Service.service_code,
        Service.description,
        func.sum(Billing.total_amount).label('revenue'),
        func.count(Billing.id).label('count'),
        func.avg(Billing.total_amount).label('avg_price')
    ).join(Billing, Billing.service_id == Service.id).filter(
        Billing.service_date >= start_date
    ).group_by(Service.id).order_by(func.sum(Billing.total_amount).desc()).limit(20).all()
    
    # Payment status
    payment_status = db.session.query(
        Billing.payment_status,
        func.count(Billing.id).label('count'),
        func.sum(Billing.total_amount).label('amount')
    ).filter(Billing.service_date >= start_date).group_by(Billing.payment_status).all()
    
    # Insurance coverage %
    avg_coverage = db.session.query(
        func.avg(Billing.insurance_covered / Billing.total_amount * 100)
    ).filter(Billing.service_date >= start_date, Billing.total_amount > 0).scalar()
    
    # Outstanding receivables
    outstanding = db.session.query(
        func.sum(Billing.total_amount - Billing.insurance_covered - Billing.patient_paid)
    ).filter(
        Billing.payment_status.in_(['Pending', 'Partial']),
        Billing.service_date >= start_date
    ).scalar()
    
    # Monthly trend
    monthly_revenue = db.session.query(
        func.date_trunc('month', Billing.service_date).label('month'),
        func.sum(Billing.total_amount).label('revenue')
    ).filter(Billing.service_date >= start_date).group_by('month').order_by('month').all()
    
    return render_template('reports/financial.html',
        days=days,
        dept_revenue=dept_revenue,
        service_revenue=service_revenue,
        payment_status=payment_status,
        avg_coverage=round(avg_coverage or 0, 1),
        outstanding=outstanding or 0,
        monthly_revenue=monthly_revenue)

@reports_bp.route('/quality')
@login_required
def quality_report():
    """Quality metrics report"""
    if current_user.role not in ['admin', 'head_nurse']:
        flash('Not authorized', 'error')
        return redirect(url_for('reports.index'))
    
    days = request.args.get('days', 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)
    
    # Bottleneck alerts
    bottlenecks = BottleneckAlert.query.filter(
        BottleneckAlert.created_at >= start_date
    ).order_by(BottleneckAlert.severity.desc(), BottleneckAlert.created_at.desc()).all()
    
    # Task completion rates
    task_completion = db.session.query(
        NursingTask.priority,
        func.count(NursingTask.id).label('total'),
        func.sum(case((NursingTask.completed == True, 1), else_=0)).label('completed')
    ).filter(NursingTask.due_date >= start_date).group_by(NursingTask.priority).all()
    
    # Medication administration timeliness
    med_timeliness = db.session.query(
        func.count(Medication.id).label('total'),
        func.sum(case((Medication.last_given <= Medication.next_due, 1), else_=0)).label('on_time')
    ).filter(Medication.next_due >= start_date).first()
    
    # AI note approval rate
    ai_approval = db.session.query(
        func.count(ClinicalNote.id).label('total'),
        func.sum(case((ClinicalNote.is_approved == True, 1), else_=0)).label('approved')
    ).filter(ClinicalNote.timestamp >= start_date).first()
    
    # Data quality flags
    billing_dq = db.session.query(
        func.sum(case((Billing.dq_amount_mismatch == True, 1), else_=0)).label('amount_mismatch'),
        func.sum(case((Billing.dq_payment_mismatch == True, 1), else_=0)).label('payment_mismatch')
    ).filter(Billing.service_date >= start_date).first()
    
    return render_template('reports/quality.html',
        days=days,
        bottlenecks=bottlenecks,
        task_completion=task_completion,
        med_timeliness=med_timeliness,
        ai_approval=ai_approval,
        billing_dq=billing_dq)

# Export endpoints
@reports_bp.route('/export/patients')
@login_required
def export_patients():
    """Export patients to CSV"""
    if current_user.role not in ['admin', 'head_nurse']:
        return jsonify({'error': 'Not authorized'}), 403
    
    days = request.args.get('days', 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)
    
    patients = Patient.query.filter(Patient.admission_date >= start_date).all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Patient ID', 'Name', 'Age', 'Gender', 'Admission Date', 'Discharge Date',
        'Status', 'Severity', 'Department', 'Diagnosis', 'Length of Stay',
        'Insurance Type', 'Billing Amount', 'Payment Status', 'Readmitted 30d'
    ])
    
    for p in patients:
        writer.writerow([
            p.patient_id, p.name, p.age, p.gender,
            p.admission_date.strftime('%Y-%m-%d') if p.admission_date else '',
            p.discharge_date.strftime('%Y-%m-%d') if p.discharge_date else '',
            p.status, p.severity, p.department.name if p.department else '',
            p.diagnosis or '', p.length_of_stay,
            p.insurance_type or '', float(p.billing_amount) if p.billing_amount else 0,
            p.payment_status, 'Yes' if p.readmitted_30d else 'No'
        ])
    
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'patients_export_{datetime.now().strftime("%Y%m%d")}.csv'
    )

@reports_bp.route('/export/billing')
@login_required
def export_billing():
    """Export billing to CSV"""
    if current_user.role != 'admin':
        return jsonify({'error': 'Not authorized'}), 403
    
    days = request.args.get('days', 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)
    
    billing = Billing.query.filter(Billing.service_date >= start_date).all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Billing ID', 'Patient ID', 'Patient Name', 'Visit ID', 'Service Date',
        'Service Code', 'Service Description', 'Quantity', 'Unit Price', 'Total Amount',
        'Insurance Covered', 'Patient Paid', 'Payment Status', 'Payment Date'
    ])
    
    for b in billing:
        writer.writerow([
            b.billing_id, b.patient.patient_id, b.patient.name,
            b.visit.visit_id if b.visit else '',
            b.service_date.strftime('%Y-%m-%d') if b.service_date else '',
            b.service_code, b.service_description, b.quantity,
            float(b.unit_price), float(b.total_amount),
            float(b.insurance_covered), float(b.patient_paid),
            b.payment_status,
            b.payment_date.strftime('%Y-%m-%d') if b.payment_date else ''
        ])
    
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'billing_export_{datetime.now().strftime("%Y%m%d")}.csv'
    )

@reports_bp.route('/export/beds')
@login_required
def export_beds():
    """Export bed occupancy to CSV"""
    if current_user.role not in ['admin', 'head_nurse']:
        return jsonify({'error': 'Not authorized'}), 403
    
    beds = Bed.query.all()
    
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        'Bed Number', 'Ward', 'Ward Type', 'Bed Type', 'Status',
        'Patient ID', 'Patient Name', 'Patient Severity',
        'Admission Date', 'Discharge Date', 'Last Cleaned'
    ])
    
    for b in beds:
        writer.writerow([
            b.bed_number, b.ward.name if b.ward else '', b.ward.ward_type if b.ward else '',
            b.bed_type, b.status,
            b.patient.patient_id if b.patient else '',
            b.patient.name if b.patient else '',
            b.patient.severity if b.patient else '',
            b.admission_date.strftime('%Y-%m-%d') if b.admission_date else '',
            b.discharge_date.strftime('%Y-%m-%d') if b.discharge_date else '',
            b.last_cleaned.strftime('%Y-%m-%d') if b.last_cleaned else ''
        ])
    
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8')),
        mimetype='text/csv',
        as_attachment=True,
        download_name=f'beds_export_{datetime.now().strftime("%Y%m%d")}.csv'
    )

# API endpoints for charts
@reports_bp.route('/api/admissions-trend')
@login_required
def api_admissions_trend():
    """Admissions trend for charts"""
    days = request.args.get('days', 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)
    
    trend = db.session.query(
        func.date_trunc('day', Patient.admission_date).label('day'),
        func.count(Patient.id).label('admissions'),
        func.sum(case((Patient.severity == 'Critical', 1), else_=0)).label('critical')
    ).filter(Patient.admission_date >= start_date).group_by('day').order_by('day').all()
    
    return jsonify([{
        'date': t.day.strftime('%Y-%m-%d'),
        'admissions': t.admissions,
        'critical': t.critical or 0
    } for t in trend])

@reports_bp.route('/api/revenue-trend')
@login_required
def api_revenue_trend():
    """Revenue trend for charts"""
    if current_user.role != 'admin':
        return jsonify({'error': 'Not authorized'}), 403
    
    days = request.args.get('days', 30, type=int)
    start_date = datetime.utcnow() - timedelta(days=days)
    
    trend = db.session.query(
        func.date_trunc('day', Billing.service_date).label('day'),
        func.sum(Billing.total_amount).label('revenue'),
        func.sum(Billing.insurance_covered).label('insurance'),
        func.sum(Billing.patient_paid).label('patient')
    ).filter(Billing.service_date >= start_date).group_by('day').order_by('day').all()
    
    return jsonify([{
        'date': t.day.strftime('%Y-%m-%d'),
        'revenue': float(t.revenue or 0),
        'insurance': float(t.insurance or 0),
        'patient': float(t.patient or 0)
    } for t in trend])

@reports_bp.route('/api/occupancy-heatmap')
@login_required
def api_occupancy_heatmap():
    """Bed occupancy heatmap data"""
    wards = Ward.query.filter_by(is_active=True).all()
    data = []
    for w in wards:
        for b in w.beds:
            data.append({
                'ward': w.name,
                'bed': b.bed_number,
                'status': b.status,
                'severity': b.patient.severity if b.patient else None
            })
    return jsonify(data)