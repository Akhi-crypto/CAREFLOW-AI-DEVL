#!/usr/bin/env python3
"""
Data Quality Assessment Script - CareFlow AI Data Engineering Pipeline
Profiles data quality: missing values, duplicates, outliers, inconsistent formats
Generates before/after quality reports
"""

import os
import sys
import pandas as pd
import numpy as np
from datetime import datetime
from pathlib import Path
import json

sys.path.append(str(Path(__file__).parent.parent))

PROCESSED_DATA_DIR = Path(__file__).parent.parent / "data" / "processed"
REPORTS_DIR = Path(__file__).parent.parent / "docs" / "quality_reports"
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

DATA_FILES = {
    "patients.csv": {
        "id_col": "patient_id",
        "date_cols": ["admission_date", "discharge_date"],
        "numeric_cols": ["age", "length_of_stay", "billing_amount"],
        "categorical_cols": ["gender", "department", "diagnosis", "severity", "insurance_type", "payment_status", "readmitted_30d"],
        "expected_range": {"age": (0, 120), "length_of_stay": (0, 365), "billing_amount": (0, 1000000)}
    },
    "visits.csv": {
        "id_col": "visit_id",
        "date_cols": ["visit_date"],
        "numeric_cols": ["vitals_hr", "vitals_spo2", "vitals_temp", "vitals_rr"],
        "categorical_cols": ["visit_type", "department", "doctor_id"],
        "expected_range": {"vitals_hr": (30, 200), "vitals_spo2": (70, 100), "vitals_temp": (34, 42), "vitals_rr": (5, 50)}
    },
    "billing.csv": {
        "id_col": "billing_id",
        "date_cols": ["service_date", "payment_date"],
        "numeric_cols": ["quantity", "unit_price", "total_amount", "insurance_covered", "patient_paid"],
        "categorical_cols": ["service_code", "service_description", "payment_status"],
        "expected_range": {"quantity": (1, 100), "unit_price": (0, 500000), "total_amount": (0, 500000)}
    },
    "beds.csv": {
        "id_col": "bed_id",
        "date_cols": ["admission_date", "discharge_date", "last_cleaned"],
        "numeric_cols": [],
        "categorical_cols": ["ward", "bed_type", "status"],
        "expected_range": {}
    }
}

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

def check_missing_values(df, filename):
    """Check for missing values in each column"""
    missing = df.isnull().sum()
    missing_pct = (missing / len(df) * 100).round(2)
    return pd.DataFrame({
        'column': missing.index,
        'missing_count': missing.values,
        'missing_pct': missing_pct.values
    }).query('missing_count > 0')

def check_duplicates(df, id_col):
    """Check for duplicate records based on ID column"""
    if id_col in df.columns:
        dup_count = df.duplicated(subset=[id_col]).sum()
        return dup_count
    return df.duplicated().sum()

def check_outliers_iqr(df, numeric_cols):
    """Detect outliers using IQR method"""
    outliers = {}
    for col in numeric_cols:
        if col in df.columns:
            Q1 = df[col].quantile(0.25)
            Q3 = df[col].quantile(0.75)
            IQR = Q3 - Q1
            lower = Q1 - 1.5 * IQR
            upper = Q3 + 1.5 * IQR
            outlier_mask = (df[col] < lower) | (df[col] > upper)
            outliers[col] = {
                'count': int(outlier_mask.sum()),
                'percentage': round(outlier_mask.sum() / len(df) * 100, 2),
                'lower_bound': round(lower, 2),
                'upper_bound': round(upper, 2),
                'min_value': round(df[col].min(), 2),
                'max_value': round(df[col].max(), 2)
            }
    return outliers

def check_range_violations(df, expected_ranges):
    """Check for values outside expected ranges"""
    violations = {}
    for col, (min_val, max_val) in expected_ranges.items():
        if col in df.columns:
            mask = (df[col] < min_val) | (df[col] > max_val)
            violations[col] = {
                'count': int(mask.sum()),
                'percentage': round(mask.sum() / len(df) * 100, 2),
                'expected_min': min_val,
                'expected_max': max_val,
                'actual_min': round(df[col].min(), 2),
                'actual_max': round(df[col].max(), 2)
            }
    return violations

def check_date_consistency(df, date_cols):
    """Check date format consistency and logical consistency"""
    issues = {}
    for col in date_cols:
        if col in df.columns:
            # Try parsing dates
            try:
                parsed = pd.to_datetime(df[col], errors='coerce')
                invalid = parsed.isna().sum()
                issues[col] = {
                    'invalid_format_count': int(invalid),
                    'invalid_format_pct': round(invalid / len(df) * 100, 2)
                }
            except:
                issues[col] = {'error': 'Could not parse dates'}
    
    # Check admission <= discharge for patients
    if 'admission_date' in df.columns and 'discharge_date' in df.columns:
        adm = pd.to_datetime(df['admission_date'], errors='coerce')
        dis = pd.to_datetime(df['discharge_date'], errors='coerce')
        invalid_logic = (adm > dis).sum()
        issues['admission_vs_discharge'] = {
            'admission_after_discharge_count': int(invalid_logic),
            'admission_after_discharge_pct': round(invalid_logic / len(df) * 100, 2)
        }
    return issues

def check_categorical_consistency(df, categorical_cols):
    """Check for inconsistent categorical values (case, whitespace, etc.)"""
    issues = {}
    for col in categorical_cols:
        if col in df.columns:
            # Check for leading/trailing whitespace
            ws_issues = df[col].astype(str).apply(lambda x: x != x.strip()).sum()
            # Check for mixed case variants
            unique_vals = df[col].dropna().unique()
            lower_vals = [str(v).lower().strip() for v in unique_vals]
            case_issues = len(unique_vals) - len(set(lower_vals))
            issues[col] = {
                'whitespace_issues': int(ws_issues),
                'case_inconsistency_count': int(case_issues),
                'unique_values': int(len(unique_vals))
            }
    return issues

def check_referential_integrity(dataframes):
    """Check foreign key relationships between tables"""
    issues = {}
    patients = dataframes.get('patients.csv')
    visits = dataframes.get('visits.csv')
    billing = dataframes.get('billing.csv')
    beds = dataframes.get('beds.csv')
    
    if patients is not None and visits is not None:
        patient_ids = set(patients['patient_id'].dropna())
        visit_patient_ids = set(visits['patient_id'].dropna())
        orphan_visits = visit_patient_ids - patient_ids
        issues['visits_orphan_patients'] = {
            'count': len(orphan_visits),
            'orphan_ids': list(orphan_visits)[:10]
        }
    
    if patients is not None and billing is not None:
        patient_ids = set(patients['patient_id'].dropna())
        bill_patient_ids = set(billing['patient_id'].dropna())
        orphan_bills = bill_patient_ids - patient_ids
        issues['billing_orphan_patients'] = {
            'count': len(orphan_bills),
            'orphan_ids': list(orphan_bills)[:10]
        }
    
    if visits is not None and billing is not None:
        visit_ids = set(visits['visit_id'].dropna())
        bill_visit_ids = set(billing['visit_id'].dropna())
        orphan_bills = bill_visit_ids - visit_ids
        issues['billing_orphan_visits'] = {
            'count': len(orphan_bills),
            'orphan_ids': list(orphan_bills)[:10]
        }
    
    if patients is not None and beds is not None:
        patient_ids = set(patients['patient_id'].dropna())
        bed_patient_ids = set(beds['patient_id'].dropna()) - {''}
        orphan_beds = bed_patient_ids - patient_ids
        issues['beds_orphan_patients'] = {
            'count': len(orphan_beds),
            'orphan_ids': list(orphan_beds)[:10]
        }
    
    return issues

def generate_quality_report(dataframes):
    """Generate comprehensive quality report"""
    report = {
        'timestamp': datetime.now().isoformat(),
        'tables': {}
    }
    
    for filename, df in dataframes.items():
        if df is None:
            continue
            
        config = DATA_FILES.get(filename, {})
        print(f"\n  Analyzing {filename}...")
        
        table_report = {
            'shape': {'rows': int(df.shape[0]), 'columns': int(df.shape[1])},
            'memory_kb': round(df.memory_usage(deep=True).sum() / 1024, 1),
            'dtypes': {col: str(dtype) for col, dtype in df.dtypes.items()},
            'missing_values': check_missing_values(df, filename).to_dict('records'),
            'duplicates': int(check_duplicates(df, config.get('id_col', ''))),
            'outliers_iqr': check_outliers_iqr(df, config.get('numeric_cols', [])),
            'range_violations': check_range_violations(df, config.get('expected_range', {})),
            'date_consistency': check_date_consistency(df, config.get('date_cols', [])),
            'categorical_consistency': check_categorical_consistency(df, config.get('categorical_cols', []))
        }
        
        # BP parsing for visits
        if filename == 'visits.csv' and 'vitals_bp' in df.columns:
            df['vitals_systolic'], df['vitals_diastolic'] = zip(*df['vitals_bp'].apply(parse_bp))
            bp_outliers = check_outliers_iqr(df, ['vitals_systolic', 'vitals_diastolic'])
            table_report['outliers_iqr'].update(bp_outliers)
        
        report['tables'][filename] = table_report
        
        # Print summary
        missing_total = sum(r['missing_count'] for r in table_report['missing_values'])
        print(f"    Rows: {table_report['shape']['rows']}, Cols: {table_report['shape']['columns']}")
        print(f"    Missing values: {missing_total}")
        print(f"    Duplicates: {table_report['duplicates']}")
        print(f"    Outlier columns: {len(table_report['outliers_iqr'])}")
        print(f"    Range violations: {len(table_report['range_violations'])}")
    
    # Referential integrity
    report['referential_integrity'] = check_referential_integrity(dataframes)
    for check, result in report['referential_integrity'].items():
        print(f"    {check}: {result['count']} issues")
    
    return report

def save_report(report):
    """Save quality report as JSON and human-readable text"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    
    # JSON report
    json_path = REPORTS_DIR / f"quality_report_{timestamp}.json"
    with open(json_path, 'w') as f:
        json.dump(report, f, indent=2, default=str)
    print(f"\n[REPORT] JSON report saved: {json_path}")
    
    # Human-readable report
    txt_path = REPORTS_DIR / f"quality_report_{timestamp}.txt"
    with open(txt_path, 'w') as f:
        f.write("=" * 80 + "\n")
        f.write("CAREFLOW AI - DATA QUALITY ASSESSMENT REPORT\n")
        f.write(f"Generated: {report['timestamp']}\n")
        f.write("=" * 80 + "\n\n")
        
        for table_name, table_report in report['tables'].items():
            f.write(f"\n{'-' * 80}\n")
            f.write(f"TABLE: {table_name}\n")
            f.write(f"{'-' * 80}\n")
            f.write(f"Shape: {table_report['shape']['rows']} rows x {table_report['shape']['columns']} columns\n")
            f.write(f"Memory: {table_report['memory_kb']} KB\n\n")
            
            # Missing values
            if table_report['missing_values']:
                f.write("MISSING VALUES:\n")
                for mv in table_report['missing_values']:
                    f.write(f"  {mv['column']}: {mv['missing_count']} ({mv['missing_pct']}%)\n")
            else:
                f.write("MISSING VALUES: None\n")
            
            f.write(f"\nDUPLICATES: {table_report['duplicates']}\n")
            
            # Outliers
            if table_report['outliers_iqr']:
                f.write("\nOUTLIERS (IQR method):\n")
                for col, stats in table_report['outliers_iqr'].items():
                    f.write(f"  {col}: {stats['count']} ({stats['percentage']}%) "
                           f"[bounds: {stats['lower_bound']} - {stats['upper_bound']}]\n")
            else:
                f.write("\nOUTLIERS: None detected\n")
            
            # Range violations
            if table_report['range_violations']:
                f.write("\nRANGE VIOLATIONS:\n")
                for col, stats in table_report['range_violations'].items():
                    f.write(f"  {col}: {stats['count']} ({stats['percentage']}%) "
                           f"[expected: {stats['expected_min']}-{stats['expected_max']}, "
                           f"actual: {stats['actual_min']}-{stats['actual_max']}]\n")
            else:
                f.write("\nRANGE VIOLATIONS: None\n")
            
            # Date consistency
            if table_report['date_consistency']:
                f.write("\nDATE CONSISTENCY:\n")
                for col, stats in table_report['date_consistency'].items():
                    if 'invalid_format_count' in stats:
                        f.write(f"  {col}: {stats['invalid_format_count']} invalid formats ({stats['invalid_format_pct']}%)\n")
                    elif 'admission_after_discharge_count' in stats:
                        f.write(f"  {col}: {stats['admission_after_discharge_count']} admissions after discharge\n")
            
            # Categorical consistency
            if table_report['categorical_consistency']:
                f.write("\nCATEGORICAL CONSISTENCY:\n")
                for col, stats in table_report['categorical_consistency'].items():
                    f.write(f"  {col}: {stats['unique_values']} unique values, "
                           f"{stats['whitespace_issues']} whitespace issues, "
                           f"{stats['case_inconsistency_count']} case inconsistencies\n")
        
        # Referential integrity
        f.write(f"\n{'-' * 80}\n")
        f.write("REFERENTIAL INTEGRITY CHECKS\n")
        f.write(f"{'-' * 80}\n")
        for check, result in report['referential_integrity'].items():
            f.write(f"\n{check}:\n")
            f.write(f"  Orphan records: {result['count']}\n")
            if result['count'] > 0:
                f.write(f"  Sample IDs: {result['orphan_ids']}\n")
    
    print(f"[REPORT] Text report saved: {txt_path}")
    return json_path, txt_path

def main():
    print("=" * 60)
    print("CAREFLOW AI - DATA QUALITY ASSESSMENT STAGE")
    print("=" * 60)
    
    # Load latest raw copies from processed directory
    dataframes = {}
    for filename in DATA_FILES.keys():
        raw_files = list(PROCESSED_DATA_DIR.glob(f"raw_*_{filename}"))
        if raw_files:
            latest = max(raw_files, key=lambda x: x.stat().st_mtime)
            df = pd.read_csv(latest)
            dataframes[filename] = df
            print(f"[OK] Loaded {filename} from {latest.name}")
        else:
            print(f"[ERROR] No raw copy found for {filename}")
            return 1
    
    print("\nRunning quality checks...")
    report = generate_quality_report(dataframes)
    
    json_path, txt_path = save_report(report)
    
    print("\n" + "=" * 60)
    print("QUALITY ASSESSMENT COMPLETE")
    print("=" * 60)
    print(f"Reports saved to: {REPORTS_DIR}")
    print("Next stage: Transformation (03_transform.py)")
    print("=" * 60)
    
    return 0

if __name__ == "__main__":
    sys.exit(main())