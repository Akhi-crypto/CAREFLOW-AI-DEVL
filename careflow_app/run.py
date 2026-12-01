#!/usr/bin/env python3
"""
CareFlow AI - Application Entry Point
Flask + PostgreSQL + SQLAlchemy
"""

import os
import sys
from app import create_app, db
from app.models import (User, Patient, Visit, Billing, Bed, Ward, Department, 
                         ClinicalNote, NursingTask, Medication, Service, 
                         BottleneckAlert, Notification, ChatMessage, ActivityLog)

# Load environment variables
from dotenv import load_dotenv
load_dotenv()

# Create Flask app
app = create_app()

@app.shell_context_processor
def make_shell_context():
    """Make models available in flask shell"""
    return {
        'db': db,
        'User': User,
        'Patient': Patient,
        'Visit': Visit,
        'Billing': Billing,
        'Bed': Bed,
        'Ward': Ward,
        'Department': Department,
        'ClinicalNote': ClinicalNote,
        'NursingTask': NursingTask,
        'Medication': Medication,
        'Service': Service,
        'BottleneckAlert': BottleneckAlert,
        'Notification': Notification,
        'ChatMessage': ChatMessage,
        'ActivityLog': ActivityLog
    }

@app.cli.command("init-db")
def init_db():
    """Initialize database with schema and seed data"""
    print("Creating database tables...")
    db.create_all()
    print("Tables created.")
    
    # Seed departments
    if Department.query.count() == 0:
        print("Seeding departments...")
        departments = [
            Department(code='CARD', name='Cardiology', description='Heart and vascular care'),
            Department(code='PULM', name='Pulmonology', description='Respiratory and lung care'),
            Department(code='ER', name='Emergency', description='Emergency and trauma care'),
            Department(code='NEURO', name='Neurology', description='Brain and nervous system'),
            Department(code='ORTHO', name='Orthopedics', description='Bone and joint care'),
            Department(code='GENMED', name='General Medicine', description='Internal medicine'),
            Department(code='ADMIN', name='Administration', description='Hospital administration')
        ]
        for dept in departments:
            db.session.add(dept)
        db.session.commit()
        print(f"Created {len(departments)} departments")
    
    # Seed wards
    if Ward.query.count() == 0:
        print("Seeding wards...")
        dept_map = {d.code: d.id for d in Department.query.all()}
        wards = [
            Ward(code='ICU', name='ICU', department_id=dept_map.get('CARD'), ward_type='ICU', total_beds=4),
            Ward(code='ER', name='Emergency Bay', department_id=dept_map.get('ER'), ward_type='Emergency', total_beds=3),
            Ward(code='CARD', name='Cardiology Ward', department_id=dept_map.get('CARD'), ward_type='Specialty', total_beds=3),
            Ward(code='PULM', name='Pulmonology Ward', department_id=dept_map.get('PULM'), ward_type='Specialty', total_beds=2),
            Ward(code='GEN', name='General Ward A', department_id=dept_map.get('GENMED'), ward_type='General', total_beds=4)
        ]
        for ward in wards:
            db.session.add(ward)
        db.session.commit()
        print(f"Created {len(wards)} wards")
    
    # Seed beds
    if Bed.query.count() == 0:
        print("Seeding beds...")
        ward_map = {w.code: w.id for w in Ward.query.all()}
        beds_data = [
            # ICU
            ('ICU-01', 'ICU', 'ICU Bed'), ('ICU-02', 'ICU', 'ICU Bed'),
            ('ICU-03', 'ICU', 'ICU Bed'), ('ICU-04', 'ICU', 'ICU Bed'),
            # Emergency
            ('ER-01', 'ER', 'Emergency Bed'), ('ER-02', 'ER', 'Emergency Bed'),
            ('ER-03', 'ER', 'Emergency Bed'),
            # Cardiology
            ('CARD-01', 'CARD', 'General Bed'), ('CARD-02', 'CARD', 'General Bed'),
            ('CARD-03', 'CARD', 'General Bed'),
            # Pulmonology
            ('PULM-01', 'PULM', 'General Bed'), ('PULM-02', 'PULM', 'General Bed'),
            # General
            ('GEN-01', 'GEN', 'General Bed'), ('GEN-02', 'GEN', 'General Bed'),
            ('GEN-03', 'GEN', 'General Bed'), ('GEN-04', 'GEN', 'General Bed')
        ]
        for bed_num, ward_code, bed_type in beds_data:
            bed = Bed(
                bed_number=bed_num,
                ward_id=ward_map[ward_code],
                bed_type=bed_type,
                status='Available'
            )
            db.session.add(bed)
        db.session.commit()
        print(f"Created {len(beds_data)} beds")
    
    # Seed services
    if Service.query.count() == 0:
        print("Seeding services...")
        services = [
            Service(service_code='ER001', description='Emergency Room Visit', category='Consultation', standard_price=5000),
            Service(service_code='LAB001', description='CBC with Differential', category='Lab', standard_price=800),
            Service(service_code='LAB002', description='Troponin I', category='Lab', standard_price=1200),
            Service(service_code='LAB003', description='CRP', category='Lab', standard_price=600),
            Service(service_code='LAB004', description='Procalcitonin', category='Lab', standard_price=1500),
            Service(service_code='LAB005', description='Electrolytes', category='Lab', standard_price=600),
            Service(service_code='LAB006', description='Dengue NS1 Ag', category='Lab', standard_price=1200),
            Service(service_code='LAB007', description='Urine Culture', category='Lab', standard_price=800),
            Service(service_code='LAB008', description='AFB Sputum', category='Lab', standard_price=500),
            Service(service_code='LAB009', description='HbA1c', category='Lab', standard_price=800),
            Service(service_code='LAB010', description='Toxicology Screen', category='Lab', standard_price=3000),
            Service(service_code='LAB011', description='Thyroid Panel', category='Lab', standard_price=2500),
            Service(service_code='IMG001', description='ECG 12-Lead', category='Imaging', standard_price=500),
            Service(service_code='IMG002', description='Chest X-Ray PA', category='Imaging', standard_price=800),
            Service(service_code='IMG003', description='Forearm X-Ray', category='Imaging', standard_price=1200),
            Service(service_code='IMG004', description='CT Head', category='Imaging', standard_price=5000),
            Service(service_code='IMG005', description='X-Ray Hip', category='Imaging', standard_price=1500),
            Service(service_code='IMG006', description='Echocardiography', category='Imaging', standard_price=3500),
            Service(service_code='IMG007', description='MRI Knee', category='Imaging', standard_price=6000),
            Service(service_code='IMG008', description='CT Abdomen', category='Imaging', standard_price=5500),
            Service(service_code='IMG009', description='MRI Spine', category='Imaging', standard_price=8000),
            Service(service_code='PROC001', description='Coronary Angiography', category='Procedure', standard_price=45000),
            Service(service_code='PROC002', description='PTCA with Stent', category='Procedure', standard_price=75000),
            Service(service_code='PROC003', description='Wound Suturing', category='Procedure', standard_price=8000),
            Service(service_code='PROC004', description='IV Thrombolysis', category='Procedure', standard_price=25000),
            Service(service_code='PROC005', description='Hip Replacement Surgery', category='Procedure', standard_price=85000),
            Service(service_code='PROC006', description='Laparoscopic Appendectomy', category='Procedure', standard_price=65000),
            Service(service_code='PROC007', description='Stress Test', category='Procedure', standard_price=8000),
            Service(service_code='PROC008', description='ORIF Ankle', category='Procedure', standard_price=45000),
            Service(service_code='PROC009', description='Craniotomy', category='Procedure', standard_price=120000),
            Service(service_code='PROC010', description='Spinal Decompression', category='Procedure', standard_price=250000),
            Service(service_code='MED001', description='Aspirin 325mg', category='Medication', standard_price=50),
            Service(service_code='MED002', description='Clopidogrel 300mg', category='Medication', standard_price=150),
            Service(service_code='MED003', description='Atorvastatin 80mg', category='Medication', standard_price=80),
            Service(service_code='MED004', description='IV Nitroglycerin', category='Medication', standard_price=2000),
            Service(service_code='MED005', description='Ceftriaxone 1g IV', category='Medication', standard_price=800),
            Service(service_code='MED006', description='O2 Therapy 4L/min', category='Medication', standard_price=500),
            Service(service_code='MED007', description='Paracetamol 650mg', category='Medication', standard_price=30),
            Service(service_code='MED008', description='Tetanus Toxoid', category='Medication', standard_price=300),
            Service(service_code='MED009', description='Amlodipine 5mg', category='Medication', standard_price=60),
            Service(service_code='MED010', description='Losartan 50mg', category='Medication', standard_price=70),
            Service(service_code='MED011', description='Budesonide Nebulizer', category='Medication', standard_price=500),
            Service(service_code='MED012', description='Salbutamol Nebulizer', category='Medication', standard_price=300),
            Service(service_code='MED013', description='Ondansetron 4mg IV', category='Medication', standard_price=200),
            Service(service_code='MED014', description='IV Fluids RL 1L', category='Medication', standard_price=400),
        ]
        for svc in services:
            db.session.add(svc)
        db.session.commit()
        print(f"Created {len(services)} services")
    
    print("Database initialization complete!")

@app.cli.command("seed-demo")
def seed_demo():
    """Seed demo users and patients"""
    print("Seeding demo data...")
    
    # Demo users
    demo_users = [
        {'employee_id': 'ADM001', 'name': 'Dr. Arvind Kulkarni', 'role': 'admin', 'department_code': 'ADMIN', 'pin': 'admin123'},
        {'employee_id': 'HN001', 'name': 'Meera Deshmukh, RN', 'role': 'head_nurse', 'department_code': 'ADMIN', 'pin': 'admin123'},
        {'employee_id': 'DOC001', 'name': 'Dr. Siddharth Rao', 'role': 'doctor', 'department_code': 'CARD', 'pin': 'admin123'},
        {'employee_id': 'ADOC001', 'name': 'Dr. Kabir Verma', 'role': 'assistant_doctor', 'department_code': 'ER', 'pin': 'admin123'},
        {'employee_id': 'NUR001', 'name': 'Priya Nair, RN', 'role': 'nurse', 'department_code': 'ER', 'pin': 'admin123'},
        {'employee_id': 'FAM001', 'name': 'Suresh Patil (Family)', 'role': 'family', 'department_code': 'ADMIN', 'pin': 'admin123'},
    ]
    
    dept_map = {d.code: d.id for d in Department.query.all()}
    
    for udata in demo_users:
        existing = User.query.filter_by(employee_id=udata['employee_id']).first()
        if not existing:
            user = User(
                employee_id=udata['employee_id'],
                name=udata['name'],
                role=udata['role'],
                department_id=dept_map.get(udata['department_code']),
                status='Active'
            )
            user.set_pin(udata['pin'])
            db.session.add(user)
    
    db.session.commit()
    print("Demo users created")
    
    # Link family user to patient (will be created by ETL)
    fam_user = User.query.filter_by(employee_id='FAM001').first()
    if fam_user:
        print("Family user ready for patient linking")

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    debug = os.environ.get('FLASK_ENV') == 'development'
    app.run(host='0.0.0.0', port=port, debug=debug)