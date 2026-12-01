"""
CareFlow AI - AI Clinical Assistant Routes
NLP analysis, clinical note generation, doctor approval workflow
"""

from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify
from flask_login import login_required, current_user
from sqlalchemy import func, or_
from datetime import datetime
from app import db
from app.models import (Patient, ClinicalNote, Visit, Medication, FamilyUpdate, 
                         User, ActivityLog, Department)

ai_bp = Blueprint('ai', __name__)

# Predefined symptoms for selection
PREDEFINED_SYMPTOMS = [
    'Chest Pain', 'Shortness of Breath', 'High Fever', 'Dizziness / Syncope',
    'Persistent Cough', 'Abdominal Pain', 'Headache / Migraine', 'Hypertension Spike',
    'Tachycardia', 'Low SpO2', 'Nausea / Vomiting', 'Trauma / Bleeding'
]

# Clinical knowledge base for NLP
CLINICAL_KNOWLEDGE = {
    'cardiac': {
        'keywords': ['chest pain', 'cardiac', 'palpitation', 'hypertension', 'tachycardia', 'bp', 'troponin', 'ecg', 'angina', 'nstemi', 'stemi', 'mi'],
        'department': 'Cardiology',
        'causes': ['Acute Coronary Syndrome (ACS)', 'Hypertensive Heart Strain', 'Costochondritis', 'Pericarditis'],
        'diagnosis': 'Suspected Acute Coronary Syndrome / Cardiac Ischemia',
        'medications': ['Aspirin 325mg PO stat', 'Atorvastatin 40-80mg OD', 'Sublingual Nitroglycerin PRN', 'Clopidogrel 300mg loading'],
        'plan': 'Continuous telemetry monitoring, serial Troponin-I at 0/4/8h, 12-lead ECG, Cardiology consult for possible catheterization.',
        'risk': 'High — ICU Monitoring Required'
    },
    'respiratory': {
        'keywords': ['breath', 'dyspnea', 'spo2', 'cough', 'pneumonia', 'asthma', 'copd', 'bronchitis', 'lung', 'wheezing', 'hypoxemia'],
        'department': 'Pulmonology',
        'causes': ['Community-Acquired Pneumonia', 'Acute Bronchitis / COPD Exacerbation', 'Viral Lower Respiratory Infection', 'Pulmonary Embolism'],
        'diagnosis': 'Acute Lower Respiratory Tract Infection / Hypoxemia',
        'medications': ['Ceftriaxone 1g IV q12h', 'Salbutamol + Budesonide Nebulization q6h', 'Paracetamol 650mg PRN fever', 'IV Methylprednisolone 40mg q12h'],
        'plan': 'Supplemental O2 to maintain SpO2 >= 94%, Chest X-Ray PA, CBC & CRP panel, ABG if severe, respiratory physiotherapy.',
        'risk': 'High — Escalate & Monitor in Critical Care' if True else 'Moderate — Active Ward/ER Observation'
    },
    'trauma': {
        'keywords': ['trauma', 'laceration', 'fracture', 'bleeding', 'fall', 'accident', 'rt a', 'road traffic', 'wound', 'injury'],
        'department': 'Emergency & Trauma',
        'causes': ['Blunt / Penetrating Soft Tissue Trauma', 'Musculoskeletal Strain or Fracture', 'Internal Injury'],
        'diagnosis': 'Acute Traumatic Injury — Post-Stabilization',
        'medications': ['Tetanus Toxoid 0.5mL IM', 'Paracetamol 650mg TDS', 'Amoxicillin-Clavulanate 625mg BD', 'IV Fluids NS/RL'],
        'plan': 'Wound irrigation & sterile dressing, X-ray imaging of affected site, neurovascular checks q2h, surgical consult if needed.',
        'risk': 'Moderate — Active Ward/ER Observation'
    },
    'gi': {
        'keywords': ['abdomen', 'gastro', 'vomit', 'dehydration', 'diarrhea', 'nausea', 'food poisoning', 'dyspepsia'],
        'department': 'General Medicine',
        'causes': ['Acute Gastroenteritis', 'Electrolyte Imbalance', 'Acid Peptic Disease', 'Surgical Abdomen'],
        'diagnosis': 'Acute Gastroenteritis with Mild Dehydration',
        'medications': ['Ondansetron 4mg IV/PO PRN', 'Pantoprazole 40mg OD', 'ORS / Ringer Lactate IV Hydration', 'Metronidazole 500mg TDS if infective'],
        'plan': 'IV fluid resuscitation, bland diet progression, stool/electrolyte panel if symptoms persist >24h, surgical referral if acute abdomen.',
        'risk': 'Low — Routine Ward Care'
    },
    'neuro': {
        'keywords': ['stroke', 'headache', 'confusion', 'seizure', 'altered sensorium', 'weakness', 'numbness', 'speech', 'vision'],
        'department': 'Neurology',
        'causes': ['Ischemic Stroke', 'Hemorrhagic Stroke', 'TIA', 'Migraine', 'Seizure Disorder', 'Metabolic Encephalopathy'],
        'diagnosis': 'Acute Neurological Event — Under Evaluation',
        'medications': ['IV Thrombolysis if eligible', 'Antiepileptics if seizure', 'Mannitol if raised ICP', 'Antihypertensives for BP control'],
        'plan': 'STAT CT Head / MRI Brain, NIHSS scoring, continuous neuro monitoring, Neurology consult, swallow eval before oral intake.',
        'risk': 'High — ICU Monitoring Required'
    }
}

def analyze_clinical_text(symptoms, raw_text, patient):
    """Analyze clinical notes using rule-based NLP"""
    combined = (' '.join(symptoms) + ' ' + (raw_text or '')).lower()
    
    # Determine primary clinical domain
    domain_scores = {}
    for domain, info in CLINICAL_KNOWLEDGE.items():
        score = sum(1 for kw in info['keywords'] if kw in combined)
        if score > 0:
            domain_scores[domain] = score
    
    primary_domain = max(domain_scores, key=domain_scores.get) if domain_scores else 'general'
    info = CLINICAL_KNOWLEDGE.get(primary_domain, CLINICAL_KNOWLEDGE['gi'])
    
    # Extract symptoms from text
    extracted_symptoms = list(set(symptoms))
    symptom_keywords = {
        'fever': 'Pyrexia / Fever',
        'cough': 'Productive/Dry Cough',
        'chest': 'Thoracic / Chest Discomfort',
        'breath': 'Dyspnea',
        'dyspnea': 'Dyspnea',
        'pain': 'Localized Pain',
        'dizzy': 'Dizziness',
        'vertigo': 'Dizziness',
        'nausea': 'GI Distress / Nausea',
        'vomit': 'GI Distress / Nausea',
        'headache': 'Headache',
        'weakness': 'Weakness',
        'confusion': 'Altered Mental Status'
    }
    
    for keyword, symptom in symptom_keywords.items():
        if keyword in combined and symptom not in extracted_symptoms:
            extracted_symptoms.append(symptom)
    
    # Build observations from vitals
    latest_visit = Visit.query.filter_by(patient_id=patient.id).order_by(Visit.visit_date.desc()).first()
    observations = []
    if latest_visit:
        observations.append(f"Vitals: BP {latest_visit.bp or 'N/A'}, HR {latest_visit.hr or 'N/A'} bpm, SpO2 {latest_visit.spo2 or 'N/A'}%, Temp {latest_visit.temp or 'N/A'}°C, RR {latest_visit.rr or 'N/A'}")
        if latest_visit.flag_hypoxemia: observations.append("Hypoxemia detected (SpO2 < 92%)")
        if latest_visit.flag_tachycardia: observations.append("Tachycardia (HR > 100 bpm)")
        if latest_visit.flag_hypertension: observations.append("Hypertension (SBP > 140)")
        if latest_visit.flag_fever: observations.append("Fever (Temp ≥ 38°C)")
    if raw_text:
        observations.append("Clinical notes reviewed and incorporated")
    
    # Adjust risk based on patient severity
    risk_map = {
        'Critical': 'High — Escalate & Monitor in Critical Care',
        'Moderate': 'Moderate — Active Ward/ER Observation',
        'Stable': 'Low — Routine Ward Care'
    }
    
    return {
        'symptoms': extracted_symptoms,
        'observations': '; '.join(observations) if observations else 'Based on intake findings and clinical assessment.',
        'possible_causes': info['causes'],
        'diagnosis': info['diagnosis'],
        'medications': info['medications'],
        'treatment_plan': info['plan'],
        'warnings': patient.severity == 'Critical' and 'HIGH PRIORITY: Immediate continuous monitoring required. Escalate to ICU/Rapid Response if SpO2 < 90% or acute hemodynamic drop.' or 'Monitor vitals every 4 hours; report fever > 38.5°C, worsening pain, or respiratory distress immediately.',
        'risk_level': risk_map.get(patient.severity, 'Moderate — Active Ward/ER Observation'),
        'suggested_department': info['department']
    }

@ai_bp.route('/')
@login_required
def index():
    """AI Clinical Assistant main page"""
    if current_user.role not in ['doctor', 'assistant_doctor', 'admin']:
        flash('Access restricted to clinical staff', 'error')
        return redirect(url_for('dashboard.index'))
    
    # Get active patients for selection
    if current_user.role == 'admin':
        patients = Patient.query.filter(Patient.status != 'Discharged').all()
    elif current_user.role == 'doctor':
        patients = Patient.query.filter_by(assigned_doctor_id=current_user.id, status='Admitted').all()
    else:  # assistant_doctor
        patients = Patient.query.filter(Patient.status == 'Admitted').all()
    
    # Pending approvals (for doctors)
    pending_approvals = []
    if current_user.role in ['doctor', 'admin']:
        pending_approvals = ClinicalNote.query.filter_by(is_approved=False).join(Patient).filter(
            or_(Patient.assigned_doctor_id == current_user.id, current_user.role == 'admin')
        ).order_by(ClinicalNote.timestamp.desc()).all()
    
    return render_template('ai/index.html',
        patients=patients,
        pending_approvals=pending_approvals,
        symptoms=PREDEFINED_SYMPTOMS)

@ai_bp.route('/analyze', methods=['POST'])
@login_required
def analyze():
    """Run AI analysis on clinical notes"""
    if current_user.role not in ['doctor', 'assistant_doctor', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    patient_id = request.form.get('patient_id')
    symptoms = request.form.getlist('symptoms')
    raw_text = request.form.get('raw_text', '').strip()
    
    if not patient_id:
        return jsonify({'error': 'Patient required'}), 400
    
    if not symptoms and not raw_text:
        return jsonify({'error': 'Select at least one symptom or enter clinical notes'}), 400
    
    patient = Patient.query.get_or_404(patient_id)
    
    # Check access
    if current_user.role not in ['admin'] and patient.assigned_doctor_id != current_user.id and current_user.role == 'doctor':
        return jsonify({'error': 'Not your patient'}), 403
    
    # Run analysis
    result = analyze_clinical_text(symptoms, raw_text, patient)
    result['patient_id'] = patient_id
    result['patient_name'] = patient.name
    result['raw_text'] = raw_text
    result['timestamp'] = datetime.utcnow().isoformat()
    
    # Store as draft in session (not saved to DB until approved)
    return jsonify(result)

@ai_bp.route('/save-draft', methods=['POST'])
@login_required
def save_draft():
    """Save AI analysis as draft clinical note"""
    if current_user.role not in ['doctor', 'assistant_doctor', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    data = request.get_json()
    
    patient_id = data.get('patient_id')
    patient = Patient.query.get_or_404(patient_id)
    
    # Check access
    if current_user.role == 'doctor' and patient.assigned_doctor_id != current_user.id and current_user.role != 'admin':
        return jsonify({'error': 'Not your patient'}), 403
    
    note = ClinicalNote(
        note_id=f'NOTE{ClinicalNote.query.count() + 1:06d}',
        patient_id=patient_id,
        author_id=current_user.id,
        timestamp=datetime.utcnow(),
        raw_text=data.get('raw_text'),
        ai_symptoms=data.get('symptoms'),
        ai_observations=data.get('observations'),
        ai_possible_causes=data.get('possible_causes'),
        ai_diagnosis=data.get('diagnosis'),
        ai_medications=data.get('medications'),
        ai_treatment_plan=data.get('treatment_plan'),
        ai_warnings=data.get('warnings'),
        ai_risk_level=data.get('risk_level'),
        is_approved=False,
        share_with_family=data.get('share_with_family', False)
    )
    
    db.session.add(note)
    db.session.commit()
    
    # Log activity
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'Created AI clinical draft for {patient.name} ({patient.patient_id})',
        entity_type='clinical_note',
        entity_id=note.id
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({'success': True, 'note_id': note.note_id, 'message': 'Draft saved for review'})

@ai_bp.route('/approve/<int:note_id>', methods=['POST'])
@login_required
def approve(note_id):
    """Approve clinical note (doctors only)"""
    if current_user.role not in ['doctor', 'admin']:
        return jsonify({'error': 'Only attending doctors can approve notes'}), 403
    
    note = ClinicalNote.query.get_or_404(note_id)
    
    if note.is_approved:
        return jsonify({'error': 'Already approved'}), 400
    
    # Check authorization
    if current_user.role == 'doctor' and note.patient.assigned_doctor_id != current_user.id:
        return jsonify({'error': 'Not your patient'}), 403
    
    # Apply any edits from request
    data = request.get_json() or {}
    if data.get('symptoms'): note.ai_symptoms = data['symptoms']
    if data.get('observations'): note.ai_observations = data['observations']
    if data.get('possible_causes'): note.ai_possible_causes = data['possible_causes']
    if data.get('diagnosis'): note.ai_diagnosis = data['diagnosis']
    if data.get('medications'): note.ai_medications = data['medications']
    if data.get('treatment_plan'): note.ai_treatment_plan = data['treatment_plan']
    if data.get('warnings'): note.ai_warnings = data['warnings']
    if data.get('risk_level'): note.ai_risk_level = data['risk_level']
    note.share_with_family = data.get('share_with_family', note.share_with_family)
    
    # Approve
    note.is_approved = True
    note.approved_by_id = current_user.id
    note.approved_at = datetime.utcnow()
    
    # Auto-add medications to patient's medication list
    if note.ai_medications:
        for med_name in note.ai_medications:
            existing = Medication.query.filter_by(
                patient_id=note.patient_id,
                name=med_name,
                status='Active'
            ).first()
            if not existing:
                med = Medication(
                    med_id=f'MED{Medication.query.count() + 1:06d}',
                    patient_id=note.patient_id,
                    clinical_note_id=note.id,
                    name=med_name,
                    dosage='As Directed',
                    frequency='Per Protocol',
                    route='As Ordered',
                    status='Active',
                    prescribed_by_id=current_user.id
                )
                db.session.add(med)
    
    # Share with family if requested
    if note.share_with_family:
        update = FamilyUpdate(
            update_id=f'FUP{FamilyUpdate.query.count() + 1:06d}',
            patient_id=note.patient_id,
            author_id=current_user.id,
            source_note_id=note.id,
            timestamp=datetime.utcnow(),
            text=f'Clinical assessment updated by {current_user.name}. Treatment plan is underway in {note.patient.department.name if note.patient.department else "the ward"}.',
            is_ai_generated=True
        )
        db.session.add(update)
    
    db.session.commit()
    
    # Log activity
    log = ActivityLog(
        log_id=f'LOG{ActivityLog.query.count() + 1:06d}',
        actor_id=current_user.id,
        action=f'Approved AI clinical note for {note.patient.name} ({note.patient.patient_id})',
        entity_type='clinical_note',
        entity_id=note.id
    )
    db.session.add(log)
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Clinical note approved and saved to EHR'})

@ai_bp.route('/reject/<int:note_id>', methods=['POST'])
@login_required
def reject(note_id):
    """Reject/delete draft note"""
    if current_user.role not in ['doctor', 'assistant_doctor', 'admin']:
        return jsonify({'error': 'Not authorized'}), 403
    
    note = ClinicalNote.query.get_or_404(note_id)
    
    if current_user.role in ['doctor', 'assistant_doctor'] and note.author_id != current_user.id and current_user.role != 'admin':
        return jsonify({'error': 'Not your draft'}), 403
    
    db.session.delete(note)
    db.session.commit()
    
    return jsonify({'success': True, 'message': 'Draft discarded'})

@ai_bp.route('/patient/<int:patient_id>')
@login_required
def patient_notes(patient_id):
    """View all clinical notes for a patient"""
    patient = Patient.query.get_or_404(patient_id)
    
    # Check access
    if current_user.role not in ['admin'] and patient.assigned_doctor_id != current_user.id and current_user.role != 'assistant_doctor':
        flash('Not authorized', 'error')
        return redirect(url_for('ai.index'))
    
    notes = ClinicalNote.query.filter_by(patient_id=patient_id).order_by(ClinicalNote.timestamp.desc()).all()
    
    return render_template('ai/patient_notes.html', patient=patient, notes=notes)

# API endpoint for getting patient's latest vitals for AI context
@ai_bp.route('/api/patient-context/<int:patient_id>')
@login_required
def api_patient_context(patient_id):
    """Get patient context for AI analysis"""
    patient = Patient.query.get_or_404(patient_id)
    
    latest_visit = Visit.query.filter_by(patient_id=patient_id).order_by(Visit.visit_date.desc()).first()
    latest_note = ClinicalNote.query.filter_by(patient_id=patient_id).order_by(ClinicalNote.timestamp.desc()).first()
    active_meds = Medication.query.filter_by(patient_id=patient_id, status='Active').all()
    
    return jsonify({
        'patient': patient.to_dict(include_details=True),
        'latest_vitals': latest_visit.to_dict() if latest_visit else None,
        'latest_note': latest_note.to_dict() if latest_note else None,
        'active_medications': [m.to_dict() for m in active_meds],
        'current_symptoms': patient.symptoms
    })