"""
CareFlow AI - Database Models
PostgreSQL with SQLAlchemy ORM
"""

from datetime import datetime, date
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from app import db

# Association tables
user_departments = db.Table('user_departments',
    db.Column('user_id', db.Integer, db.ForeignKey('users.id'), primary_key=True),
    db.Column('department_id', db.Integer, db.ForeignKey('departments.id'), primary_key=True)
)

class User(UserMixin, db.Model):
    """User model with role-based access control"""
    __tablename__ = 'users'
    
    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.String(20), unique=True, nullable=False, index=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=True)
    role = db.Column(db.String(30), nullable=False, index=True)  # admin, head_nurse, nurse, doctor, assistant_doctor, family
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    pin_hash = db.Column(db.String(256), nullable=False)
    phone = db.Column(db.String(20), nullable=True)
    status = db.Column(db.String(20), default='Active')  # Active, Inactive, On Leave
    last_login = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    department = db.relationship('Department', backref='users')
    assigned_patients = db.relationship('Patient', foreign_keys='Patient.assigned_doctor_id', backref='assigned_doctor')
    assigned_nurse_patients = db.relationship('Patient', foreign_keys='Patient.assigned_nurse_id', backref='assigned_nurse')
    nursing_tasks = db.relationship('NursingTask', backref='assigned_user')
    clinical_notes = db.relationship('ClinicalNote', backref='author')
    handover_notes = db.relationship('HandoverNote', backref='author')
    chat_messages = db.relationship('ChatMessage', backref='sender')
    activity_logs = db.relationship('ActivityLog', backref='actor')
    
    # Family-specific
    linked_patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=True)
    linked_patient = db.relationship('Patient', foreign_keys=[linked_patient_id], backref='family_members')
    
    ROLES = {
        'admin': {'label': 'Administrator', 'color': 'indigo', 'level': 6},
        'head_nurse': {'label': 'Head Nurse', 'color': 'purple', 'level': 5},
        'doctor': {'label': 'Attending Doctor', 'color': 'blue', 'level': 4},
        'assistant_doctor': {'label': 'Assistant Doctor', 'color': 'cyan', 'level': 3},
        'nurse': {'label': 'Staff Nurse', 'color': 'teal', 'level': 2},
        'family': {'label': 'Family Member', 'color': 'amber', 'level': 1}
    }
    
    def set_pin(self, pin):
        self.pin_hash = generate_password_hash(pin)
    
    def check_pin(self, pin):
        return check_password_hash(self.pin_hash, pin)
    
    def get_role_info(self):
        return self.ROLES.get(self.role, {'label': self.role, 'color': 'gray', 'level': 0})
    
    def has_permission(self, required_role_level):
        return self.get_role_info()['level'] >= required_role_level
    
    def can_access_patient(self, patient):
        if self.role == 'admin':
            return True
        if self.role == 'family':
            return patient.id == self.linked_patient_id
        if self.role in ['doctor', 'assistant_doctor']:
            return patient.assigned_doctor_id == self.id
        if self.role in ['nurse', 'head_nurse']:
            return patient.assigned_nurse_id == self.id or self.role == 'head_nurse'
        return False
    
    def to_dict(self):
        return {
            'id': self.id,
            'employee_id': self.employee_id,
            'name': self.name,
            'email': self.email,
            'role': self.role,
            'role_label': self.get_role_info()['label'],
            'role_color': self.get_role_info()['color'],
            'department': self.department.name if self.department else None,
            'status': self.status,
            'last_login': self.last_login.isoformat() if self.last_login else None
        }
    
    def __repr__(self):
        return f'<User {self.employee_id} - {self.name} ({self.role})>'


class Department(db.Model):
    """Hospital departments"""
    __tablename__ = 'departments'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {'id': self.id, 'code': self.code, 'name': self.name}
    
    def __repr__(self):
        return f'<Department {self.code}: {self.name}>'


class Ward(db.Model):
    """Hospital wards"""
    __tablename__ = 'wards'
    
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(10), unique=True, nullable=False)
    name = db.Column(db.String(100), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    ward_type = db.Column(db.String(20), nullable=False)  # ICU, Emergency, General, Specialty
    total_beds = db.Column(db.Integer, default=0)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    # Relationships
    department = db.relationship('Department', backref='wards')
    beds = db.relationship('Bed', backref='ward')
    
    @property
    def occupied_count(self):
        return Bed.query.filter_by(ward_id=self.id, status='Occupied').count()
    
    @property
    def available_count(self):
        return Bed.query.filter_by(ward_id=self.id, status='Available').count()
    
    @property
    def occupancy_rate(self):
        if self.total_beds == 0:
            return 0
        return round((self.occupied_count / self.total_beds) * 100, 1)
    
    def to_dict(self):
        return {
            'id': self.id,
            'code': self.code,
            'name': self.name,
            'department': self.department.name if self.department else None,
            'ward_type': self.ward_type,
            'total_beds': self.total_beds,
            'occupied': self.occupied_count,
            'available': self.available_count,
            'occupancy_rate': self.occupancy_rate
        }
    
    def __repr__(self):
        return f'<Ward {self.code}: {self.name}>'


class Bed(db.Model):
    """Hospital beds with 3-state lifecycle"""
    __tablename__ = 'beds'
    
    id = db.Column(db.Integer, primary_key=True)
    bed_number = db.Column(db.String(20), nullable=False)
    ward_id = db.Column(db.Integer, db.ForeignKey('wards.id'), nullable=False)
    bed_type = db.Column(db.String(20), nullable=False)  # ICU, Emergency, General, Specialty
    status = db.Column(db.String(20), default='Available', index=True)  # Available, Occupied, Cleaning, Maintenance
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=True, index=True)
    admission_date = db.Column(db.DateTime, nullable=True)
    discharge_date = db.Column(db.DateTime, nullable=True)
    last_cleaned = db.Column(db.DateTime, nullable=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    patient = db.relationship('Patient', backref='bed')
    
    def occupy(self, patient_id):
        self.status = 'Occupied'
        self.patient_id = patient_id
        self.admission_date = datetime.utcnow()
        self.discharge_date = None
    
    def discharge(self):
        self.status = 'Cleaning'
        self.patient_id = None
        self.discharge_date = datetime.utcnow()
    
    def mark_available(self):
        self.status = 'Available'
        self.last_cleaned = datetime.utcnow()
    
    def to_dict(self):
        return {
            'id': self.id,
            'bed_number': self.bed_number,
            'ward': self.ward.name if self.ward else None,
            'ward_id': self.ward_id,
            'bed_type': self.bed_type,
            'status': self.status,
            'patient': self.patient.name if self.patient else None,
            'patient_id': self.patient_id,
            'admission_date': self.admission_date.isoformat() if self.admission_date else None
        }
    
    def __repr__(self):
        return f'<Bed {self.bed_number} ({self.status})>'


class Patient(db.Model):
    """Patient records with clinical data"""
    __tablename__ = 'patients'
    
    id = db.Column(db.Integer, primary_key=True)
    patient_id = db.Column(db.String(20), unique=True, nullable=False, index=True)  # CF-1001 format
    name = db.Column(db.String(100), nullable=False, index=True)
    age = db.Column(db.Integer, nullable=False)
    gender = db.Column(db.String(10), nullable=False)  # Male, Female, Other
    phone = db.Column(db.String(20), nullable=True)
    emergency_contact = db.Column(db.String(100), nullable=True)
    emergency_phone = db.Column(db.String(20), nullable=True)
    
    # Admission info
    admission_date = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    discharge_date = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(30), default='Admitted', index=True)  # Admitted, Discharged, Transferred, Observation
    severity = db.Column(db.String(15), nullable=False, index=True)  # Critical, Moderate, Stable
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    diagnosis = db.Column(db.String(200), nullable=True)
    chief_complaint = db.Column(db.Text, nullable=True)
    symptoms = db.Column(db.JSON, nullable=True)  # Array of symptom strings
    
    # Assignments
    assigned_doctor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    assigned_nurse_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)
    bed_id = db.Column(db.Integer, db.ForeignKey('beds.id'), nullable=True, index=True)
    
    # Insurance & Billing
    insurance_type = db.Column(db.String(30), nullable=True)  # Private, Government, Self-pay
    billing_amount = db.Column(db.Numeric(12, 2), default=0)
    payment_status = db.Column(db.String(20), default='Pending')  # Paid, Pending, Partial, Overdue
    
    # Clinical flags
    readmitted_30d = db.Column(db.Boolean, default=False)
    isolation_required = db.Column(db.Boolean, default=False)
    allergies = db.Column(db.Text, nullable=True)
    medications_current = db.Column(db.JSON, nullable=True)
    
    # Metadata
    length_of_stay = db.Column(db.Integer, default=0)  # Calculated field
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    department = db.relationship('Department', backref='patients')
    visits = db.relationship('Visit', backref='patient', order_by='Visit.visit_date.desc()')
    billing_items = db.relationship('Billing', backref='patient')
    clinical_notes = db.relationship('ClinicalNote', backref='patient', order_by='ClinicalNote.timestamp.desc()')
    nursing_tasks = db.relationship('NursingTask', backref='patient')
    medications = db.relationship('Medication', backref='patient')
    family_updates = db.relationship('FamilyUpdate', backref='patient')
    
    @property
    def current_vitals(self):
        latest_visit = Visit.query.filter_by(patient_id=self.id).order_by(Visit.visit_date.desc()).first()
        if latest_visit:
            return {
                'bp': latest_visit.bp,
                'hr': latest_visit.hr,
                'spo2': latest_visit.spo2,
                'temp': latest_visit.temp,
                'rr': latest_visit.rr,
                'updated_at': latest_visit.visit_date.isoformat()
            }
        return None
    
    def calculate_los(self):
        if self.discharge_date:
            return (self.discharge_date - self.admission_date).days
        return (datetime.utcnow() - self.admission_date).days
    
    def to_dict(self, include_details=False):
        data = {
            'id': self.id,
            'patient_id': self.patient_id,
            'name': self.name,
            'age': self.age,
            'gender': self.gender,
            'admission_date': self.admission_date.isoformat() if self.admission_date else None,
            'discharge_date': self.discharge_date.isoformat() if self.discharge_date else None,
            'status': self.status,
            'severity': self.severity,
            'department': self.department.name if self.department else None,
            'diagnosis': self.diagnosis,
            'bed': self.bed.bed_number if self.bed else None,
            'assigned_doctor': self.assigned_doctor.name if self.assigned_doctor else None,
            'assigned_nurse': self.assigned_nurse.name if self.assigned_nurse else None,
            'insurance_type': self.insurance_type,
            'billing_amount': float(self.billing_amount) if self.billing_amount else 0,
            'payment_status': self.payment_status,
            'readmitted_30d': self.readmitted_30d,
            'length_of_stay': self.length_of_stay or self.calculate_los()
        }
        if include_details:
            data.update({
                'phone': self.phone,
                'emergency_contact': self.emergency_contact,
                'emergency_phone': self.emergency_phone,
                'chief_complaint': self.chief_complaint,
                'symptoms': self.symptoms,
                'allergies': self.allergies,
                'current_vitals': self.current_vitals
            })
        return data
    
    def __repr__(self):
        return f'<Patient {self.patient_id}: {self.name} ({self.severity})>'


class Visit(db.Model):
    """Clinical visits/encounters"""
    __tablename__ = 'visits'
    
    id = db.Column(db.Integer, primary_key=True)
    visit_id = db.Column(db.String(20), unique=True, nullable=False, index=True)  # VIS001 format
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False, index=True)
    visit_date = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    visit_type = db.Column(db.String(20), nullable=False)  # Admission, Follow-up, Discharge, Emergency, Consultation
    department_id = db.Column(db.Integer, db.ForeignKey('departments.id'), nullable=True)
    doctor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    
    # Clinical data
    chief_complaint = db.Column(db.Text, nullable=True)
    bp_systolic = db.Column(db.Integer, nullable=True)
    bp_diastolic = db.Column(db.Integer, nullable=True)
    hr = db.Column(db.Integer, nullable=True)  # Heart rate
    spo2 = db.Column(db.Integer, nullable=True)  # SpO2 %
    temp = db.Column(db.Float, nullable=True)  # Temperature Celsius
    rr = db.Column(db.Integer, nullable=True)  # Respiratory rate
    notes = db.Column(db.Text, nullable=True)
    
    # Derived clinical flags
    flag_hypoxemia = db.Column(db.Boolean, default=False)
    flag_tachycardia = db.Column(db.Boolean, default=False)
    flag_bradycardia = db.Column(db.Boolean, default=False)
    flag_hypertension = db.Column(db.Boolean, default=False)
    flag_hypotension = db.Column(db.Boolean, default=False)
    flag_fever = db.Column(db.Boolean, default=False)
    flag_tachypnea = db.Column(db.Boolean, default=False)
    vital_severity_score = db.Column(db.Integer, default=0)  # 0-4
    
    # Metadata
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    department = db.relationship('Department')
    doctor = db.relationship('User', foreign_keys=[doctor_id])
    billing_items = db.relationship('Billing', backref='visit')
    
    @property
    def bp(self):
        if self.bp_systolic and self.bp_diastolic:
            return f"{self.bp_systolic}/{self.bp_diastolic}"
        return None
    
    @bp.setter
    def bp(self, value):
        if value and '/' in str(value):
            parts = str(value).split('/')
            self.bp_systolic = int(parts[0]) if parts[0].isdigit() else None
            self.bp_diastolic = int(parts[1]) if parts[1].isdigit() else None
    
    def evaluate_clinical_flags(self):
        """Evaluate and set clinical flags based on vitals"""
        self.flag_hypoxemia = self.spo2 is not None and self.spo2 < 92
        self.flag_tachycardia = self.hr is not None and self.hr > 100
        self.flag_bradycardia = self.hr is not None and self.hr < 60
        self.flag_hypertension = self.bp_systolic is not None and self.bp_systolic > 140
        self.flag_hypotension = self.bp_systolic is not None and self.bp_systolic < 90
        self.flag_fever = self.temp is not None and self.temp >= 38.0
        self.flag_tachypnea = self.rr is not None and self.rr > 20
        
        # Calculate severity score (0-4)
        score = 0
        if self.flag_hypoxemia: score += 1
        if self.flag_tachycardia or self.flag_bradycardia: score += 1
        if self.flag_hypertension or self.flag_hypotension: score += 1
        if self.flag_fever: score += 1
        self.vital_severity_score = score
    
    def to_dict(self):
        return {
            'id': self.id,
            'visit_id': self.visit_id,
            'patient_id': self.patient_id,
            'visit_date': self.visit_date.isoformat() if self.visit_date else None,
            'visit_type': self.visit_type,
            'department': self.department.name if self.department else None,
            'doctor': self.doctor.name if self.doctor else None,
            'chief_complaint': self.chief_complaint,
            'bp': self.bp,
            'hr': self.hr,
            'spo2': self.spo2,
            'temp': self.temp,
            'rr': self.rr,
            'notes': self.notes,
            'vital_severity_score': self.vital_severity_score,
            'clinical_flags': {
                'hypoxemia': self.flag_hypoxemia,
                'tachycardia': self.flag_tachycardia,
                'bradycardia': self.flag_bradycardia,
                'hypertension': self.flag_hypertension,
                'hypotension': self.flag_hypotension,
                'fever': self.flag_fever,
                'tachypnea': self.flag_tachypnea
            }
        }
    
    def __repr__(self):
        return f'<Visit {self.visit_id}: Patient {self.patient_id}>'


class Billing(db.Model):
    """Billing line items"""
    __tablename__ = 'billing'
    
    id = db.Column(db.Integer, primary_key=True)
    billing_id = db.Column(db.String(20), unique=True, nullable=False, index=True)  # BILL001 format
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False, index=True)
    visit_id = db.Column(db.Integer, db.ForeignKey('visits.id'), nullable=True, index=True)
    service_id = db.Column(db.Integer, db.ForeignKey('services.id'), nullable=True)
    
    service_date = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    service_code = db.Column(db.String(20), nullable=False)
    service_description = db.Column(db.String(200), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    unit_price = db.Column(db.Numeric(10, 2), nullable=False)
    total_amount = db.Column(db.Numeric(12, 2), nullable=False)
    
    insurance_covered = db.Column(db.Numeric(12, 2), default=0)
    patient_paid = db.Column(db.Numeric(12, 2), default=0)
    payment_status = db.Column(db.String(20), default='Pending')  # Paid, Pending, Partial, Denied
    payment_date = db.Column(db.DateTime, nullable=True)
    
    # Data quality flags
    dq_amount_mismatch = db.Column(db.Boolean, default=False)
    dq_payment_mismatch = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    service = db.relationship('Service')
    
    @property
    def insurance_coverage_pct(self):
        if self.total_amount and self.total_amount > 0:
            return round(float(self.insurance_covered) / float(self.total_amount) * 100, 1)
        return 0
    
    def to_dict(self):
        return {
            'id': self.id,
            'billing_id': self.billing_id,
            'patient_id': self.patient_id,
            'visit_id': self.visit_id,
            'service_date': self.service_date.isoformat() if self.service_date else None,
            'service_code': self.service_code,
            'service_description': self.service_description,
            'quantity': self.quantity,
            'unit_price': float(self.unit_price),
            'total_amount': float(self.total_amount),
            'insurance_covered': float(self.insurance_covered),
            'patient_paid': float(self.patient_paid),
            'payment_status': self.payment_status,
            'insurance_coverage_pct': self.insurance_coverage_pct,
            'dq_flags': {
                'amount_mismatch': self.dq_amount_mismatch,
                'payment_mismatch': self.dq_payment_mismatch
            }
        }
    
    def __repr__(self):
        return f'<Billing {self.billing_id}: {self.service_description} - {self.total_amount}>'


class Service(db.Model):
    """Medical services/procedures master data"""
    __tablename__ = 'services'
    
    id = db.Column(db.Integer, primary_key=True)
    service_code = db.Column(db.String(20), unique=True, nullable=False, index=True)
    description = db.Column(db.String(200), nullable=False)
    category = db.Column(db.String(50), nullable=True)  # Lab, Imaging, Procedure, Medication, Consultation
    standard_price = db.Column(db.Numeric(10, 2), nullable=True)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'service_code': self.service_code,
            'description': self.description,
            'category': self.category,
            'standard_price': float(self.standard_price) if self.standard_price else None
        }
    
    def __repr__(self):
        return f'<Service {self.service_code}: {self.description}>'


class ClinicalNote(db.Model):
    """Clinical notes with AI analysis"""
    __tablename__ = 'clinical_notes'
    
    id = db.Column(db.Integer, primary_key=True)
    note_id = db.Column(db.String(20), unique=True, nullable=False)  # NOTE001 format
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    raw_text = db.Column(db.Text, nullable=True)  # Original doctor notes
    
    # AI-extracted structured data
    ai_symptoms = db.Column(db.JSON, nullable=True)
    ai_observations = db.Column(db.Text, nullable=True)
    ai_possible_causes = db.Column(db.JSON, nullable=True)
    ai_diagnosis = db.Column(db.String(200), nullable=True)
    ai_medications = db.Column(db.JSON, nullable=True)
    ai_treatment_plan = db.Column(db.Text, nullable=True)
    ai_warnings = db.Column(db.Text, nullable=True)
    ai_risk_level = db.Column(db.String(20), nullable=True)
    
    # Approval workflow
    is_approved = db.Column(db.Boolean, default=False)
    approved_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    approved_at = db.Column(db.DateTime, nullable=True)
    share_with_family = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    approved_by = db.relationship('User', foreign_keys=[approved_by_id])
    
    def to_dict(self):
        return {
            'id': self.id,
            'note_id': self.note_id,
            'patient_id': self.patient_id,
            'author': self.author.name if self.author else None,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'raw_text': self.raw_text,
            'ai_summary': {
                'symptoms': self.ai_symptoms,
                'observations': self.ai_observations,
                'possible_causes': self.ai_possible_causes,
                'diagnosis': self.ai_diagnosis,
                'medications': self.ai_medications,
                'treatment_plan': self.ai_treatment_plan,
                'warnings': self.ai_warnings,
                'risk_level': self.ai_risk_level
            },
            'is_approved': self.is_approved,
            'approved_by': self.approved_by.name if self.approved_by else None,
            'approved_at': self.approved_at.isoformat() if self.approved_at else None,
            'share_with_family': self.share_with_family
        }
    
    def __repr__(self):
        return f'<ClinicalNote {self.note_id}: Patient {self.patient_id}>'


class NursingTask(db.Model):
    """Nursing task management"""
    __tablename__ = 'nursing_tasks'
    
    id = db.Column(db.Integer, primary_key=True)
    task_id = db.Column(db.String(20), unique=True, nullable=False)  # TASK001 format
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False, index=True)
    assigned_to_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False, index=True)
    
    title = db.Column(db.String(200), nullable=False)
    description = db.Column(db.Text, nullable=True)
    priority = db.Column(db.String(15), default='Routine')  # Critical, High, Moderate, Routine
    due_date = db.Column(db.DateTime, nullable=True)
    completed = db.Column(db.Boolean, default=False)
    completed_at = db.Column(db.DateTime, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'task_id': self.task_id,
            'patient': self.patient.name if self.patient else None,
            'patient_id': self.patient_id,
            'assigned_to': self.assigned_user.name if self.assigned_user else None,
            'title': self.title,
            'description': self.description,
            'priority': self.priority,
            'due_date': self.due_date.isoformat() if self.due_date else None,
            'completed': self.completed,
            'completed_at': self.completed_at.isoformat() if self.completed_at else None
        }
    
    def __repr__(self):
        return f'<NursingTask {self.task_id}: {self.title}>'


class Medication(db.Model):
    """Patient medication orders"""
    __tablename__ = 'medications'
    
    id = db.Column(db.Integer, primary_key=True)
    med_id = db.Column(db.String(20), unique=True, nullable=False)  # MED001 format
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False, index=True)
    clinical_note_id = db.Column(db.Integer, db.ForeignKey('clinical_notes.id'), nullable=True)
    
    name = db.Column(db.String(100), nullable=False)
    dosage = db.Column(db.String(50), nullable=True)
    frequency = db.Column(db.String(50), nullable=True)  # e.g., "Every 6 hours", "Daily at 8 AM"
    route = db.Column(db.String(20), nullable=True)  # PO, IV, IM, SC, Topical
    start_date = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    end_date = db.Column(db.DateTime, nullable=True)
    status = db.Column(db.String(20), default='Active')  # Active, Completed, Discontinued, On Hold
    prescribed_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    
    # Administration tracking
    last_given = db.Column(db.DateTime, nullable=True)
    last_given_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    next_due = db.Column(db.DateTime, nullable=True)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    prescribed_by = db.relationship('User', foreign_keys=[prescribed_by_id])
    last_given_by = db.relationship('User', foreign_keys=[last_given_by_id])
    
    def to_dict(self):
        return {
            'id': self.id,
            'med_id': self.med_id,
            'patient_id': self.patient_id,
            'name': self.name,
            'dosage': self.dosage,
            'frequency': self.frequency,
            'route': self.route,
            'start_date': self.start_date.isoformat() if self.start_date else None,
            'end_date': self.end_date.isoformat() if self.end_date else None,
            'status': self.status,
            'last_given': self.last_given.isoformat() if self.last_given else None,
            'next_due': self.next_due.isoformat() if self.next_due else None
        }
    
    def __repr__(self):
        return f'<Medication {self.med_id}: {self.name}>'


class HandoverNote(db.Model):
    """Shift handover notes"""
    __tablename__ = 'handover_notes'
    
    id = db.Column(db.Integer, primary_key=True)
    note_id = db.Column(db.String(20), unique=True, nullable=False)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    shift = db.Column(db.String(30), nullable=True)  # Morning, Evening, Night
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    note = db.Column(db.Text, nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=True)
    is_critical = db.Column(db.Boolean, default=False)
    
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    
    def to_dict(self):
        return {
            'id': self.id,
            'note_id': self.note_id,
            'author': self.author.name if self.author else None,
            'shift': self.shift,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'note': self.note,
            'patient': self.patient.name if self.patient else None,
            'is_critical': self.is_critical
        }
    
    def __repr__(self):
        return f'<HandoverNote {self.note_id} by {self.author_id}>'


class FamilyUpdate(db.Model):
    """Family portal updates (privacy-filtered)"""
    __tablename__ = 'family_updates'
    
    id = db.Column(db.Integer, primary_key=True)
    update_id = db.Column(db.String(20), unique=True, nullable=False)
    patient_id = db.Column(db.Integer, db.ForeignKey('patients.id'), nullable=False, index=True)
    author_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    source_note_id = db.Column(db.Integer, db.ForeignKey('clinical_notes.id'), nullable=True)
    
    timestamp = db.Column(db.DateTime, nullable=False, default=datetime.utcnow, index=True)
    text = db.Column(db.Text, nullable=False)  # Sanitized text for family
    is_ai_generated = db.Column(db.Boolean, default=False)
    
    def to_dict(self):
        return {
            'id': self.id,
            'update_id': self.update_id,
            'patient_id': self.patient_id,
            'author': self.author.name if self.author else None,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'text': self.text,
            'is_ai_generated': self.is_ai_generated
        }
    
    def __repr__(self):
        return f'<FamilyUpdate {self.update_id} for Patient {self.patient_id}>'


class BottleneckAlert(db.Model):
    """AI-predicted operational bottlenecks"""
    __tablename__ = 'bottleneck_alerts'
    
    id = db.Column(db.Integer, primary_key=True)
    alert_id = db.Column(db.String(20), unique=True, nullable=False)
    department = db.Column(db.String(50), nullable=False, index=True)  # Pharmacy, Housekeeping, Radiology, Lab
    severity = db.Column(db.String(15), nullable=False)  # High, Medium, Low
    prediction = db.Column(db.Text, nullable=False)
    recommended_action = db.Column(db.Text, nullable=False)
    is_resolved = db.Column(db.Boolean, default=False)
    resolved_by_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    resolved_at = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    
    resolved_by = db.relationship('User', foreign_keys=[resolved_by_id])
    
    def to_dict(self):
        return {
            'id': self.id,
            'alert_id': self.alert_id,
            'department': self.department,
            'severity': self.severity,
            'prediction': self.prediction,
            'recommended_action': self.recommended_action,
            'is_resolved': self.is_resolved,
            'resolved_by': self.resolved_by.name if self.resolved_by else None,
            'resolved_at': self.resolved_at.isoformat() if self.resolved_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }
    
    def __repr__(self):
        return f'<BottleneckAlert {self.alert_id}: {self.department} ({self.severity})>'


class Notification(db.Model):
    """System notifications"""
    __tablename__ = 'notifications'
    
    id = db.Column(db.Integer, primary_key=True)
    notif_id = db.Column(db.String(20), unique=True, nullable=False)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True, index=True)  # Null = broadcast
    title = db.Column(db.String(100), nullable=False)
    message = db.Column(db.Text, nullable=False)
    type = db.Column(db.String(20), default='info')  # info, warning, critical, success
    is_read = db.Column(db.Boolean, default=False)
    read_at = db.Column(db.DateTime, nullable=True)
    related_entity_type = db.Column(db.String(30), nullable=True)  # patient, visit, task, bed
    related_entity_id = db.Column(db.Integer, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    
    user = db.relationship('User')
    
    def to_dict(self):
        return {
            'id': self.id,
            'notif_id': self.notif_id,
            'title': self.title,
            'message': self.message,
            'type': self.type,
            'is_read': self.is_read,
            'read_at': self.read_at.isoformat() if self.read_at else None,
            'created_at': self.created_at.isoformat() if self.created_at else None
        }


class ChatMessage(db.Model):
    """Internal staff communication"""
    __tablename__ = 'chat_messages'
    
    id = db.Column(db.Integer, primary_key=True)
    msg_id = db.Column(db.String(20), unique=True, nullable=False)
    channel = db.Column(db.String(50), nullable=False, index=True)  # #ER-Triage, #ICU-Floor, #Pharmacy-Sync, #General
    sender_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=False)
    message = db.Column(db.Text, nullable=False)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    is_system = db.Column(db.Boolean, default=False)
    
    sender = db.relationship('User')
    
    def to_dict(self):
        return {
            'id': self.id,
            'msg_id': self.msg_id,
            'channel': self.channel,
            'sender': self.sender.name if self.sender else 'System',
            'sender_role': self.sender.role if self.sender else None,
            'message': self.message,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None,
            'is_system': self.is_system
        }


class ActivityLog(db.Model):
    """Audit trail for all user actions"""
    __tablename__ = 'activity_logs'
    
    id = db.Column(db.Integer, primary_key=True)
    log_id = db.Column(db.String(20), unique=True, nullable=False)
    actor_id = db.Column(db.Integer, db.ForeignKey('users.id'), nullable=True)
    action = db.Column(db.Text, nullable=False)
    entity_type = db.Column(db.String(30), nullable=True)  # patient, visit, bed, task, note
    entity_id = db.Column(db.Integer, nullable=True)
    ip_address = db.Column(db.String(45), nullable=True)
    user_agent = db.Column(db.String(200), nullable=True)
    timestamp = db.Column(db.DateTime, default=datetime.utcnow, index=True)
    
    actor = db.relationship('User')
    
    def to_dict(self):
        return {
            'id': self.id,
            'log_id': self.log_id,
            'actor': self.actor.name if self.actor else 'System',
            'actor_role': self.actor.role if self.actor else None,
            'action': self.action,
            'entity_type': self.entity_type,
            'entity_id': self.entity_id,
            'timestamp': self.timestamp.isoformat() if self.timestamp else None
        }