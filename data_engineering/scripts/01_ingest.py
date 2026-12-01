#!/usr/bin/env python3
"""
Data Ingestion Script - CareFlow AI Data Engineering Pipeline
Ingests raw CSV data from data/raw/ and validates basic structure
"""

import os
import sys
import pandas as pd
from datetime import datetime
from pathlib import Path

# Add parent directory to path
sys.path.append(str(Path(__file__).parent.parent))

RAW_DATA_DIR = Path(__file__).parent.parent / "data" / "raw"
PROCESSED_DATA_DIR = Path(__file__).parent.parent / "data" / "processed"

EXPECTED_FILES = {
    "patients.csv": ["patient_id", "name", "age", "gender", "admission_date", "discharge_date", 
                     "department", "diagnosis", "severity", "length_of_stay", "insurance_type", 
                     "billing_amount", "payment_status", "readmitted_30d"],
    "visits.csv": ["visit_id", "patient_id", "visit_date", "visit_type", "department", "doctor_id",
                   "chief_complaint", "vitals_bp", "vitals_hr", "vitals_spo2", "vitals_temp", "vitals_rr", "notes"],
    "billing.csv": ["billing_id", "patient_id", "visit_id", "service_date", "service_code", 
                    "service_description", "quantity", "unit_price", "total_amount", "insurance_covered", 
                    "patient_paid", "payment_status", "payment_date"],
    "beds.csv": ["bed_id", "ward", "bed_type", "status", "patient_id", "admission_date", 
                 "discharge_date", "last_cleaned"]
}

def check_raw_files_exist():
    """Verify all expected raw CSV files exist"""
    missing_files = []
    for filename in EXPECTED_FILES.keys():
        filepath = RAW_DATA_DIR / filename
        if not filepath.exists():
            missing_files.append(filename)
    return missing_files

def load_and_validate_csv(filename, expected_columns):
    """Load CSV and validate column structure"""
    filepath = RAW_DATA_DIR / filename
    try:
        df = pd.read_csv(filepath)
        print(f"  [OK] Loaded {filename}: {df.shape[0]} rows, {df.shape[1]} columns")
        
        # Check columns
        missing_cols = set(expected_columns) - set(df.columns)
        extra_cols = set(df.columns) - set(expected_columns)
        
        if missing_cols:
            print(f"    [WARN] Missing expected columns: {missing_cols}")
        if extra_cols:
            print(f"    [INFO] Extra columns found: {extra_cols}")
            
        return df
    except Exception as e:
        print(f"  [ERROR] Failed to load {filename}: {e}")
        return None

def save_raw_copy(df, filename):
    """Save a timestamped copy of raw data to processed for audit trail"""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_path = PROCESSED_DATA_DIR / f"raw_{timestamp}_{filename}"
    df.to_csv(output_path, index=False)
    print(f"  [SAVED] Raw copy saved to {output_path}")
    return output_path

def main():
    print("=" * 60)
    print("CAREFLOW AI - DATA INGESTION STAGE")
    print("=" * 60)
    print(f"Raw data directory: {RAW_DATA_DIR}")
    print(f"Processed data directory: {PROCESSED_DATA_DIR}")
    print()
    
    # Check files exist
    missing = check_raw_files_exist()
    if missing:
        print(f"[ERROR] Missing raw files: {missing}")
        print("Please ensure all CSV files are in data/raw/")
        return 1
    
    print("[OK] All expected raw files found")
    print()
    
    # Load and validate each file
    dataframes = {}
    for filename, expected_cols in EXPECTED_FILES.items():
        print(f"Processing {filename}...")
        df = load_and_validate_csv(filename, expected_cols)
        if df is not None:
            dataframes[filename] = df
            save_raw_copy(df, filename)
        print()
    
    # Basic data summary
    print("=" * 60)
    print("INGESTION SUMMARY")
    print("=" * 60)
    for filename, df in dataframes.items():
        print(f"{filename}: {df.shape[0]} records, {df.shape[1]} fields")
        print(f"  Memory usage: {df.memory_usage(deep=True).sum() / 1024:.1f} KB")
        print(f"  Date range: {df.select_dtypes(include=['object']).apply(lambda x: x.astype(str).str.contains(r'\d{4}-\d{2}-\d{2}')).any()}")
    print()
    print("[OK] Ingestion complete. Ready for quality assessment stage.")
    print("=" * 60)
    
    return 0

if __name__ == "__main__":
    sys.exit(main())