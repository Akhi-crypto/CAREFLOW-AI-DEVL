# CareFlow AI Data Engineering Pipeline - Architecture

## Data Flow Architecture

```mermaid
flowchart TD
    %% Sources
    subgraph Sources["📥 Data Sources"]
        CSV1["patients.csv\n(Demographics, Clinical, Billing)"]
        CSV2["visits.csv\n(Clinical Visits, Vitals)"]
        CSV3["billing.csv\n(Line-item Billing)"]
        CSV4["beds.csv\n(Bed Management)"]
    end

    %% Ingestion
    subgraph Ingestion["🔄 Stage 1: Ingestion"]
        INGEST["01_ingest.py\n- Load CSV files\n- Validate schema\n- Archive raw copies\n- Basic structure check"]
    end

    %% Quality
    subgraph Quality["🔍 Stage 2: Quality Assessment"]
        QUAL["02_quality.py\n- Missing values analysis\n- Duplicate detection\n- Outlier detection (IQR)\n- Range validation\n- Date consistency\n- Categorical consistency\n- Referential integrity\n- Before/After reports"]
    end

    %% Transformation
    subgraph Transform["⚙️ Stage 3: Transformation / ETL"]
        TRANSFORM["03_transform.py\n- Clean & standardize\n- Parse BP into systolic/diastolic\n- Clinical flag derivation\n- Vital severity scoring\n- Age groups, time dimensions\n- Billing verification\n- Star schema creation\n- 6 Dimensions + 2 Facts\n- SQLite persistence\n- Index optimization"]
    end

    %% Storage
    subgraph Storage["💾 Stage 4: Storage"]
        SQLITE[("SQLite: careflow.db\n- dim_patient\n- dim_time\n- dim_service\n- dim_department\n- dim_doctor\n- dim_ward\n- fact_encounter\n- fact_billing\n- Analytical Views")]
        CSV_OUT["Processed CSVs\n- For inspection/export"]
    end

    %% BI
    subgraph BI["📊 Stage 5: BI Visualization"]
        METABASE["Metabase Dashboard\nPort 3000\n- KPI Cards\n- Dept Utilization\n- Monthly Trends\n- Severity Distribution\n- Revenue Analysis\n- Clinical Flags\n- Service Revenue\n- Readmission Analysis\n- Bed Occupancy\n- Payment Mix"]
    end

    %% Connections
    CSV1 --> INGEST
    CSV2 --> INGEST
    CSV3 --> INGEST
    CSV4 --> INGEST

    INGEST --> QUAL
    QUAL --> TRANSFORM
    TRANSFORM --> SQLITE
    TRANSFORM --> CSV_OUT
    SQLITE --> METABASE

    %% Styling
    classDef source fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
    classDef stage fill:#fff3e0,stroke:#f57c00,stroke-width:2px
    classDef storage fill:#e8f5e9,stroke:#388e3c,stroke-width:2px
    classDef bi fill:#fce4ec,stroke:#c2185b,stroke-width:2px

    class CSV1,CSV2,CSV3,CSV4 source
    class INGEST,QUAL,TRANSFORM stage
    class SQLITE,CSV_OUT storage
    class METABASE bi
```

## Component Details

### 1. Data Ingestion (`01_ingest.py`)
- **Input**: 4 CSV files in `data/raw/`
- **Validation**: Schema verification, column presence, data type checks
- **Output**: Timestamped raw copies in `data/processed/` for audit trail
- **Automation**: Single command execution, no manual steps

### 2. Quality Assessment (`02_quality.py`)
- **Missing Values**: Count and percentage per column
- **Duplicates**: Primary key and full-row duplication
- **Outliers**: IQR method for all numeric columns
- **Range Checks**: Domain-specific valid ranges (e.g., SpO2 70-100, HR 30-200)
- **Date Consistency**: Format validation, admission ≤ discharge logic
- **Categorical Consistency**: Whitespace, case variations
- **Referential Integrity**: Foreign key validation across all tables
- **Output**: JSON + human-readable text reports in `docs/quality_reports/`

### 3. Transformation / ETL (`03_transform.py`)
- **Cleaning**: Standardize categoricals, parse dates, split BP
- **Enrichment**: 
  - Clinical flags (hypoxemia, tachycardia, hypertension, fever)
  - Vital severity score (0-4)
  - Age groups, admission patterns, time dimensions
  - Billing verification (quantity × price, insurance + patient = total)
- **Star Schema**: 6 dimension tables + 2 fact tables
- **Storage**: SQLite with indexes for query performance
- **Views**: Pre-built analytical views for BI

### 4. Storage (SQLite + CSV)
- **SQLite**: `sql/careflow.db` - Primary analytical store
- **Tables**: 6 dimensions, 2 facts, 5 analytical views
- **Indexes**: On all foreign keys and high-cardinality columns
- **Processed CSVs**: For export, backup, or external tools

### 5. BI Dashboard (Metabase)
- **Platform**: Metabase (open-source, self-hosted)
- **Connection**: Direct SQLite file mount
- **Dashboards**: 
  - Executive KPIs (Visits, Patients, LOS, Revenue)
  - Department utilization & trends
  - Clinical severity & flags
  - Revenue analysis (by dept, service, payer)
  - Readmission risk factors
  - Bed occupancy
- **Access**: http://localhost:3000

## Technology Justification

| Component | Technology | Justification |
|-----------|------------|---------------|
| Ingestion/Transform | Python 3.11+, Pandas | Native CSV support, powerful data manipulation, no external deps |
| Quality Assessment | Pandas, NumPy | Statistical functions (quantile, IQR), vectorized operations |
| Storage | SQLite | Zero-config, file-based, supports SQL, perfect for <100K rows |
| BI | Metabase | Open-source, SQL-native, auto-dashboards, embeddable |
| Orchestration | Docker Compose | Single-command startup, reproducible environment |
| Documentation | Mermaid + Markdown | Version-controlled, renders in GitHub |

## Distributed Processing Decision

**Not Required** - Dataset size: ~35 patients, 49 visits, 150 billing lines, 16 beds
- Total records: < 300 rows across all tables
- Processing time: < 2 seconds on single core
- Memory usage: < 10 MB
- SQLite handles this trivially
- **If scale grows**: Migrate to PostgreSQL + Apache Spark (add `spark` service to docker-compose)

## Data Quality: Before vs After

| Metric | Before (Raw) | After (Processed) |
|--------|--------------|-------------------|
| Missing Values | Unknown | 0 (all handled) |
| Duplicate PKs | Possible | 0 (enforced) |
| BP Parsing | Single string | Systolic + Diastolic numeric |
| Clinical Flags | None | 4 binary flags + severity score |
| Billing Validation | None | 2 automated checks |
| Referential Integrity | Unverified | Enforced via FK + views |
| Time Dimensions | Raw strings | Full date dimension with 10 attributes |

## Running the Pipeline

```bash
# 1. Run ETL pipeline (sequential)
cd data_engineering
python scripts/01_ingest.py
python scripts/02_quality.py
python scripts/03_transform.py

# 2. Start BI Dashboard
docker-compose up -d
# Open http://localhost:3000

# 3. Verify database
sqlite3 sql/careflow.db ".tables"
sqlite3 sql/careflow.db "SELECT * FROM vw_monthly_dept_utilization;"
```

## Folder Structure

```
data_engineering/
├── data/
│   ├── raw/           # Source CSV files (immutable)
│   └── processed/     # Timestamped raw copies + processed CSVs
├── scripts/
│   ├── 01_ingest.py
│   ├── 02_quality.py
│   └── 03_transform.py
├── sql/
│   ├── schema.sql     # DDL with views
│   └── careflow.db    # SQLite database (generated)
├── metabase/
│   ├── metabase_config.json  # Dashboard definition
│   └── metabase-data/        # Metabase application DB
├── docs/
│   └── quality_reports/      # JSON + text quality reports
├── notebooks/                # Jupyter notebooks for exploration
├── docker-compose.yml        # BI stack
└── README.md
```

## Key Insights Enabled

1. **Department Efficiency**: Visits, LOS, revenue by department
2. **Clinical Patterns**: Severity trends, vital flag correlations
3. **Financial Health**: Insurance vs patient payment mix, service profitability
4. **Capacity Planning**: Bed occupancy by ward, admission patterns
5. **Quality Monitoring**: Readmission rates by severity/diagnosis
6. **Operational**: Weekend vs weekday admission patterns