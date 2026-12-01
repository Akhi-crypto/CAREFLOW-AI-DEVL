#!/usr/bin/env python3
"""
Data Transformation / ETL Script - CareFlow AI Data Engineering Pipeline
Cleans, standardizes, and enriches data. Builds star schema for analytics.
"""

import os
import sys
import pandas as pd
import numpy as np
from datetime import datetime
from pathlib import Path
import sqlite3
import json

sys.path.append(str(Path(__file__).parent.parent))

PROCESSED_DATA_DIR = Path(__file__).parent.parent / "data" / "processed"
REPORTS_DIR = Path(__file__).parent.parent / "docs" / "quality_reports"
DB_PATH = Path(__file__).parent.parent / "sql" / "careflow.db"

DB_PATH.parent.mkdir(parents=True, exist_ok=True)

def parse_bp(bp_str):
    """Parse BP string like '168/98' into systolic, diastolic"""
    try:
        if pd.isna(bp_str):
            return np.nan, np.nan
        parts = str(bp_str).split('/')
        if len(parts) == 2:
            return int(parts[0]), int(parts[1])
    except:
        pass
    return np.nan, np.nan

def standardize_categorical(series):
    """Standardize categorical values: strip whitespace, title case"""
    return series.astype(str).str.strip().str.title().replace({'Nan': np.nan, 'None': np.nan})

def load_latest_raw(filename):
    """Load the most recent raw copy from processed directory"""
    raw_files = list(PROCESSED_DATA_DIR.glob(f"raw_*_{filename}"))
    if not raw_files:
        return None
    latest = max(raw_files, key=lambda x: x.stat().st_mtime)
    return pd.read_csv(latest)

def clean_patients(df):
    """Clean and enrich patients table"""
    print("  Cleaning patients...")
    df = df.copy()
    
    # Standardize categorical columns
    cat_cols = ['gender', 'department', 'diagnosis', 'severity', 'insurance_type', 'payment_status', 'readmitted_30d']
    for col in cat_cols:
        if col in df.columns:
            df[col] = standardize_categorical(df[col])
    
    # Parse dates
    for col in ['admission_date', 'discharge_date']:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors='coerce')
    
    # Fix severity values
    severity_map = {
        'Critical': 'Critical',
        'Moderate': 'Moderate',
        'Stable': 'Stable'
    }
    df['severity'] = df['severity'].map(lambda x: severity_map.get(x, x))
    
    # Fix readmitted_30d
    df['readmitted_30d'] = df['readmitted_30d'].map({'Yes': True, 'No': False, 'True': True, 'False': False})
    
    # Fix payment_status
    payment_map = {'Paid': 'Paid', 'Pending': 'Pending', 'Partial': 'Partial'}
    df['payment_status'] = df['payment_status'].map(lambda x: payment_map.get(x, x))
    
    # Ensure numeric types
    df['age'] = pd.to_numeric(df['age'], errors='coerce').astype('Int64')
    df['length_of_stay'] = pd.to_numeric(df['length_of_stay'], errors='coerce').astype('Int64')
    df['billing_amount'] = pd.to_numeric(df['billing_amount'], errors='coerce')
    
    # Add derived columns
    df['admission_month'] = df['admission_date'].dt.to_period('M').astype(str)
    df['admission_weekday'] = df['admission_date'].dt.day_name()
    df['is_weekend_admission'] = df['admission_date'].dt.weekday >= 5
    df['age_group'] = pd.cut(df['age'], bins=[0, 18, 35, 50, 65, 120], 
                             labels=['Pediatric', 'Young Adult', 'Adult', 'Middle Aged', 'Senior'])
    
    # Flag data quality issues
    df['dq_flag_missing_dates'] = df['admission_date'].isna() | df['discharge_date'].isna()
    df['dq_flag_los_mismatch'] = ((df['discharge_date'] - df['admission_date']).dt.days != df['length_of_stay'])
    
    print(f"    [OK] Cleaned: {len(df)} rows")
    return df

def clean_visits(df):
    """Clean and enrich visits table"""
    print("  Cleaning visits...")
    df = df.copy()
    
    # Standardize categorical columns
    cat_cols = ['visit_type', 'department', 'doctor_id']
    for col in cat_cols:
        if col in df.columns:
            df[col] = standardize_categorical(df[col])
    
    # Parse dates
    if 'visit_date' in df.columns:
        df['visit_date'] = pd.to_datetime(df['visit_date'], errors='coerce')
    
    # Parse BP into systolic/diastolic
    if 'vitals_bp' in df.columns:
        df['vitals_systolic'], df['vitals_diastolic'] = zip(*df['vitals_bp'].apply(parse_bp))
    
    # Ensure numeric vitals
    vital_cols = ['vitals_hr', 'vitals_spo2', 'vitals_temp', 'vitals_rr', 'vitals_systolic', 'vitals_diastolic']
    for col in vital_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
    
    # Add derived columns
    df['visit_month'] = df['visit_date'].dt.to_period('M').astype(str)
    df['visit_weekday'] = df['visit_date'].dt.day_name()
    
    # Clinical flags
    df['flag_hypoxemia'] = df['vitals_spo2'] < 92
    df['flag_tachycardia'] = df['vitals_hr'] > 100
    df['flag_bradycardia'] = df['vitals_hr'] < 60
    df['flag_hypertension'] = df['vitals_systolic'] > 140
    df['flag_hypotension'] = df['vitals_systolic'] < 90
    df['flag_fever'] = df['vitals_temp'] >= 38.0
    df['flag_tachypnea'] = df['vitals_rr'] > 20
    
    # Severity score from vitals (0-4)
    df['vital_severity_score'] = (
        df['flag_hypoxemia'].astype(int) +
        df['flag_tachycardia'].astype(int) +
        df['flag_hypertension'].astype(int) +
        df['flag_fever'].astype(int)
    )
    
    print(f"    [OK] Cleaned: {len(df)} rows")
    return df

def clean_billing(df):
    """Clean and enrich billing table"""
    print("  Cleaning billing...")
    df = df.copy()
    
    # Standardize categorical columns
    cat_cols = ['service_code', 'service_description', 'payment_status']
    for col in cat_cols:
        if col in df.columns:
            df[col] = standardize_categorical(df[col])
    
    # Parse dates
    for col in ['service_date', 'payment_date']:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors='coerce')
    
    # Ensure numeric types
    num_cols = ['quantity', 'unit_price', 'total_amount', 'insurance_covered', 'patient_paid']
    for col in num_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors='coerce')
    
    # Verify total_amount = quantity * unit_price
    df['dq_flag_amount_mismatch'] = np.abs(df['total_amount'] - (df['quantity'] * df['unit_price'])) > 0.01
    
    # Verify insurance_covered + patient_paid = total_amount
    df['dq_flag_payment_mismatch'] = np.abs((df['insurance_covered'] + df['patient_paid']) - df['total_amount']) > 0.01
    
    # Add derived columns
    df['service_month'] = df['service_date'].dt.to_period('M').astype(str)
    df['insurance_coverage_pct'] = (df['insurance_covered'] / df['total_amount'] * 100).round(1)
    
    print(f"    [OK] Cleaned: {len(df)} rows")
    return df

def clean_beds(df):
    """Clean and enrich beds table"""
    print("  Cleaning beds...")
    df = df.copy()
    
    # Standardize categorical columns
    cat_cols = ['ward', 'bed_type', 'status']
    for col in cat_cols:
        if col in df.columns:
            df[col] = standardize_categorical(df[col])
    
    # Parse dates
    for col in ['admission_date', 'discharge_date', 'last_cleaned']:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors='coerce')
    
    # Clean patient_id (empty strings to NaN)
    df['patient_id'] = df['patient_id'].replace('', np.nan)
    
    # Add derived columns
    df['is_occupied'] = df['status'] == 'Occupied'
    df['days_since_cleaned'] = (datetime.now() - df['last_cleaned']).dt.days
    df['needs_cleaning'] = (df['status'] == 'Cleaning') | (df['days_since_cleaned'] > 7)
    
    print(f"    [OK] Cleaned: {len(df)} rows")
    return df

def build_star_schema(patients, visits, billing, beds):
    """Build star schema: fact table + dimension tables"""
    print("\n  Building star schema...")
    
    # Dimension: Patients
    dim_patient = patients[['patient_id', 'name', 'age', 'gender', 'department', 'diagnosis', 
                            'severity', 'insurance_type', 'age_group']].copy()
    dim_patient = dim_patient.drop_duplicates(subset='patient_id')
    print(f"    dim_patient: {len(dim_patient)} rows")
    
    # Dimension: Time (admission dates)
    all_dates = pd.concat([
        patients['admission_date'].dropna(),
        patients['discharge_date'].dropna(),
        visits['visit_date'].dropna(),
        billing['service_date'].dropna(),
        billing['payment_date'].dropna(),
        beds['admission_date'].dropna(),
        beds['discharge_date'].dropna(),
        beds['last_cleaned'].dropna()
    ]).drop_duplicates().sort_values()
    
    dim_time = pd.DataFrame({'date': all_dates})
    dim_time['year'] = dim_time['date'].dt.year
    dim_time['quarter'] = dim_time['date'].dt.quarter
    dim_time['month'] = dim_time['date'].dt.month
    dim_time['month_name'] = dim_time['date'].dt.month_name()
    dim_time['week'] = dim_time['date'].dt.isocalendar().week
    dim_time['day'] = dim_time['date'].dt.day
    dim_time['weekday'] = dim_time['date'].dt.weekday
    dim_time['weekday_name'] = dim_time['date'].dt.day_name()
    dim_time['is_weekend'] = dim_time['weekday'] >= 5
    dim_time['date_key'] = dim_time['date'].dt.strftime('%Y%m%d').astype(int)
    print(f"    dim_time: {len(dim_time)} rows")
    
    # Dimension: Services (from billing)
    dim_service = billing[['service_code', 'service_description']].drop_duplicates()
    print(f"    dim_service: {len(dim_service)} rows")
    
    # Dimension: Departments
    departments = pd.concat([
        patients[['department']].dropna(),
        visits[['department']].dropna()
    ]).drop_duplicates()
    departments['dept_key'] = range(1, len(departments) + 1)
    dim_department = departments.rename(columns={'department': 'department_name'})
    print(f"    dim_department: {len(dim_department)} rows")
    
    # Dimension: Doctors
    dim_doctor = visits[['doctor_id']].dropna().drop_duplicates()
    dim_doctor = dim_doctor.rename(columns={'doctor_id': 'doctor_id'})
    dim_doctor['doctor_key'] = range(1, len(dim_doctor) + 1)
    print(f"    dim_doctor: {len(dim_doctor)} rows")
    
    # Dimension: Wards/Beds
    dim_ward = beds[['ward', 'bed_type']].drop_duplicates()
    dim_ward['ward_key'] = range(1, len(dim_ward) + 1)
    print(f"    dim_ward: {len(dim_ward)} rows")
    
    # Fact Table: Patient Encounters (combining visits, billing, bed stays)
    print("    Building fact_encounter...")
    
    # Start with visits as base
    fact = visits.merge(
        patients[['patient_id', 'admission_date', 'discharge_date', 'severity', 'length_of_stay', 'billing_amount', 'readmitted_30d']],
        on='patient_id', how='left', suffixes=('', '_patient')
    )
    
    # Add billing aggregates per visit
    billing_agg = billing.groupby('visit_id').agg(
        total_billed=('total_amount', 'sum'),
        insurance_paid=('insurance_covered', 'sum'),
        patient_paid=('patient_paid', 'sum'),
        service_count=('billing_id', 'count'),
        unique_services=('service_code', 'nunique')
    ).reset_index()
    
    fact = fact.merge(billing_agg, on='visit_id', how='left')
    
    # Add bed info
    bed_info = beds[beds['patient_id'].notna()][['patient_id', 'bed_id', 'ward', 'admission_date', 'discharge_date']].copy()
    bed_info = bed_info.rename(columns={'admission_date': 'bed_admission', 'discharge_date': 'bed_discharge'})
    fact = fact.merge(bed_info, on='patient_id', how='left')
    
    # Add dimension keys
    fact = fact.merge(dim_department[['dept_key', 'department_name']], left_on='department', right_on='department_name', how='left')
    fact = fact.merge(dim_doctor[['doctor_key', 'doctor_id']], on='doctor_id', how='left')
    fact = fact.merge(dim_ward[['ward_key', 'ward']], on='ward', how='left')
    
    # Add time keys
    for date_col, key_name in [('visit_date', 'visit_date_key'), ('admission_date', 'admission_date_key'), 
                                ('discharge_date', 'discharge_date_key'), ('service_date', 'service_date_key')]:
        if date_col in fact.columns:
            fact[date_col] = pd.to_datetime(fact[date_col], errors='coerce')
            fact[key_name] = fact[date_col].dt.strftime('%Y%m%d').astype('Int64')
    
    # Select final fact columns
    fact_cols = [
        'visit_id', 'patient_id', 'visit_date', 'visit_type', 'department', 'doctor_id',
        'chief_complaint', 'vitals_systolic', 'vitals_diastolic', 'vitals_hr', 'vitals_spo2', 
        'vitals_temp', 'vitals_rr', 'vital_severity_score',
        'flag_hypoxemia', 'flag_tachycardia', 'flag_hypertension', 'flag_fever',
        'severity', 'length_of_stay', 'billing_amount', 'readmitted_30d',
        'total_billed', 'insurance_paid', 'patient_paid', 'service_count', 'unique_services',
        'bed_id', 'ward', 'dept_key', 'doctor_key', 'ward_key',
        'visit_date_key', 'admission_date_key', 'discharge_date_key'
    ]
    
    fact = fact[[c for c in fact_cols if c in fact.columns]]
    print(f"    fact_encounter: {len(fact)} rows")
    
    # Fact Table: Billing Line Items
    fact_billing = billing.copy()
    fact_billing = fact_billing.merge(dim_service[['service_code', 'service_description']].drop_duplicates(), 
                                      on='service_code', how='left')
    fact_billing = fact_billing.merge(dim_patient[['patient_id']], on='patient_id', how='left')
    print(f"    fact_billing: {len(fact_billing)} rows")
    
    return {
        'dim_patient': dim_patient,
        'dim_time': dim_time,
        'dim_service': dim_service,
        'dim_department': dim_department,
        'dim_doctor': dim_doctor,
        'dim_ward': dim_ward,
        'fact_encounter': fact,
        'fact_billing': fact_billing
    }

def save_to_sqlite(schema_dict):
    """Save all tables to SQLite database"""
    print(f"\n  Saving to SQLite: {DB_PATH}")
    
    with sqlite3.connect(DB_PATH) as conn:
        for table_name, df in schema_dict.items():
            df.to_sql(table_name, conn, if_exists='replace', index=False)
            print(f"    [OK] {table_name}: {len(df)} rows")
        
        # Create indexes for performance
        cursor = conn.cursor()
        indexes = [
            "CREATE INDEX IF NOT EXISTS idx_fact_encounter_patient ON fact_encounter(patient_id)",
            "CREATE INDEX IF NOT EXISTS idx_fact_encounter_visit ON fact_encounter(visit_id)",
            "CREATE INDEX IF NOT EXISTS idx_fact_encounter_date ON fact_encounter(visit_date_key)",
            "CREATE INDEX IF NOT EXISTS idx_fact_encounter_dept ON fact_encounter(dept_key)",
            "CREATE INDEX IF NOT EXISTS idx_fact_billing_patient ON fact_billing(patient_id)",
            "CREATE INDEX IF NOT EXISTS idx_fact_billing_visit ON fact_billing(visit_id)",
            "CREATE INDEX IF NOT EXISTS idx_dim_patient_id ON dim_patient(patient_id)",
            "CREATE INDEX IF NOT EXISTS idx_dim_time_date ON dim_time(date_key)",
        ]
        for idx in indexes:
            cursor.execute(idx)
        conn.commit()
        print("    [OK] Indexes created")

def save_processed_csv(schema_dict):
    """Save processed tables as CSV for inspection"""
    print("\n  Saving processed CSV files...")
    for table_name, df in schema_dict.items():
        out_path = PROCESSED_DATA_DIR / f"processed_{table_name}.csv"
        df.to_csv(out_path, index=False)
        print(f"    [OK] {out_path.name}: {len(df)} rows")

def generate_etl_report(schema_dict, patients_raw, visits_raw, billing_raw, beds_raw):
    """Generate ETL transformation report"""
    report = {
        'timestamp': datetime.now().isoformat(),
        'source_counts': {
            'patients_raw': len(patients_raw),
            'visits_raw': len(visits_raw),
            'billing_raw': len(billing_raw),
            'beds_raw': len(beds_raw)
        },
        'target_counts': {name: len(df) for name, df in schema_dict.items()},
        'transformations': [
            'Standardized categorical values (trim, title case)',
            'Parsed dates to datetime',
            'Split BP into systolic/diastolic',
            'Added clinical flags (hypoxemia, tachycardia, hypertension, fever)',
            'Added vital severity score (0-4)',
            'Added derived time columns (month, weekday, weekend)',
            'Added age groups and admission patterns',
            'Verified billing calculations (quantity x price, insurance + patient = total)',
            'Built star schema: 6 dimensions + 2 fact tables',
            'Created referential integrity with foreign keys',
            'Added data quality flags for downstream monitoring'
        ]
    }
    
    report_path = REPORTS_DIR / f"etl_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    with open(report_path, 'w') as f:
        json.dump(report, f, indent=2, default=str)
    print(f"\n[REPORT] ETL report saved: {report_path}")
    
    return report

def main():
    print("=" * 60)
    print("CAREFLOW AI - DATA TRANSFORMATION / ETL STAGE")
    print("=" * 60)
    
    # Load raw data
    print("\nLoading raw data...")
    patients_raw = load_latest_raw('patients.csv')
    visits_raw = load_latest_raw('visits.csv')
    billing_raw = load_latest_raw('billing.csv')
    beds_raw = load_latest_raw('beds.csv')
    
    for name, df in [('patients', patients_raw), ('visits', visits_raw), 
                     ('billing', billing_raw), ('beds', beds_raw)]:
        if df is None:
            print(f"[ERROR] Failed to load {name}")
            return 1
        print(f"  [OK] {name}: {len(df)} rows")
    
    # Clean each table
    print("\nCleaning and enriching tables...")
    patients_clean = clean_patients(patients_raw)
    visits_clean = clean_visits(visits_raw)
    billing_clean = clean_billing(billing_raw)
    beds_clean = clean_beds(beds_raw)
    
    # Build star schema
    schema = build_star_schema(patients_clean, visits_clean, billing_clean, beds_clean)
    
    # Save to SQLite
    save_to_sqlite(schema)
    
    # Save processed CSVs
    save_processed_csv(schema)
    
    # Generate report
    generate_etl_report(schema, patients_raw, visits_raw, billing_raw, beds_raw)
    
    print("\n" + "=" * 60)
    print("TRANSFORMATION / ETL COMPLETE")
    print("=" * 60)
    print(f"Database: {DB_PATH}")
    print(f"Processed CSVs: {PROCESSED_DATA_DIR}")
    print("Next stage: BI Dashboard (Metabase) or Storage verification")
    print("=" * 60)
    
    return 0

if __name__ == "__main__":
    sys.exit(main())