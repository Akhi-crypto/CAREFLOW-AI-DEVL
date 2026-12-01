#!/usr/bin/env python3
"""
Metabase Launcher - Run Metabase BI Dashboard without Docker
Downloads Metabase JAR and runs it directly with Java
"""

import os
import sys
import subprocess
import urllib.request
from pathlib import Path

METABASE_DIR = Path(__file__).parent.parent / "metabase"
METABASE_DATA_DIR = METABASE_DIR / "metabase-data"
METABASE_JAR = METABASE_DIR / "metabase.jar"
METABASE_CONFIG = METABASE_DIR / "metabase_config.json"
CAREFLOW_DB = Path(__file__).parent.parent / "sql" / "careflow.db"

METABASE_VERSION = "v0.48.6"
METABASE_URL = f"https://downloads.metabase.com/{METABASE_VERSION}/metabase.jar"

def check_java():
    """Check if Java is installed"""
    try:
        result = subprocess.run(["java", "-version"], capture_output=True, text=True)
        if result.returncode == 0:
            print(f"[OK] Java found: {result.stderr.splitlines()[0]}")
            return True
    except FileNotFoundError:
        pass
    print("[ERROR] Java not found. Please install Java 11+ (JDK or JRE)")
    print("  Download from: https://adoptium.net/ or https://www.oracle.com/java/technologies/downloads/")
    return False

def download_metabase():
    """Download Metabase JAR if not present"""
    if METABASE_JAR.exists():
        print(f"[OK] Metabase JAR already exists: {METABASE_JAR}")
        return True
    
    print(f"Downloading Metabase {METABASE_VERSION}...")
    METABASE_DIR.mkdir(parents=True, exist_ok=True)
    
    try:
        urllib.request.urlretrieve(METABASE_URL, METABASE_JAR)
        print(f"[OK] Downloaded to {METABASE_JAR}")
        return True
    except Exception as e:
        print(f"[ERROR] Failed to download Metabase: {e}")
        print(f"  Manual download: {METABASE_URL}")
        return False

def setup_database():
    """Verify CareFlow database exists"""
    if not CAREFLOW_DB.exists():
        print(f"[ERROR] CareFlow database not found: {CAREFLOW_DB}")
        print("  Run the ETL pipeline first: python scripts/03_transform.py")
        return False
    print(f"[OK] Database found: {CAREFLOW_DB}")
    return True

def run_metabase():
    """Launch Metabase"""
    METABASE_DATA_DIR.mkdir(parents=True, exist_ok=True)
    
    env = os.environ.copy()
    env.update({
        "MB_DB_TYPE": "sqlite",
        "MB_DB_FILE": str(METABASE_DATA_DIR / "metabase.db"),
        "JAVA_TIMEZONE": "UTC",
        "MB_JETTY_PORT": "3000",
        "MB_SITE_NAME": "CareFlow AI Analytics"
    })
    
    print("\n" + "=" * 60)
    print("Starting Metabase BI Dashboard...")
    print("=" * 60)
    print(f"Database: {CAREFLOW_DB}")
    print(f"Metabase data: {METABASE_DATA_DIR}")
    print(f"Port: 3000")
    print(f"URL: http://localhost:3000")
    print("=" * 60)
    print("\nPress Ctrl+C to stop\n")
    
    # Run Metabase with the CareFlow database as a read-only additional database
    # We'll use the MB_DB_FILE for Metabase's internal DB, and add careflow.db via the UI
    # Or we can set up the database connection via the config
    cmd = [
        "java", "-jar", str(METABASE_JAR)
    ]
    
    try:
        subprocess.run(cmd, env=env, cwd=METABASE_DIR)
    except KeyboardInterrupt:
        print("\n\nMetabase stopped.")
    except Exception as e:
        print(f"\n[ERROR] Error running Metabase: {e}")
        return 1
    
    return 0

def main():
    print("=" * 60)
    print("CAREFLOW AI - METABASE LAUNCHER (No Docker)")
    print("=" * 60)
    
    if not check_java():
        return 1
    
    if not download_metabase():
        return 1
    
    if not setup_database():
        return 1
    
    return run_metabase()

if __name__ == "__main__":
    sys.exit(main())