# 🧬 Variant Drug Pipeline

**Identify genomic variants from sequencing data and match them to FDA-approved drugs — all in a reproducible Nextflow pipeline.**

```mermaid
flowchart LR
    A["Raw FASTQ"] --> B["FastQC"]
    B --> C["BWA-MEM Alignment"]
    C --> D["Samtools Sort"]
    D --> E["bcftools Call"]
    E --> F["Ensembl VEP API"]
    F --> G["CIViC Drug Lookup"]
    G --> H["Streamlit Dashboard"]
    style H fill:#4CAF50,color:#fff
    style G fill:#FF9800,color:#fff
```

## Why This Matters

Automating the identification of targetable oncogenic variants accelerates personalized cancer therapies. This pipeline takes raw sequencing data and produces a clinical report of actionable drug targets.

## Pipeline Steps

| Step | Tool | Description |
|------|------|-------------|
| 1 | FastQC | Quality control of raw reads |
| 2 | BWA-MEM | Align reads to human reference (GRCh38 chr22) |
| 3 | Samtools | Sort and index alignments |
| 4 | bcftools | Variant calling (mpileup + call) |
| 5 | Ensembl VEP API | Annotate variants with gene names and consequences |
| 6 | CIViC Database | Cross-reference variants with drug interaction data |
| 7 | Streamlit | Interactive clinical report dashboard |

## Quick Start

```bash
# Run the full pipeline
nextflow run main.nf -profile standard

# Launch the dashboard
pip install streamlit pandas
streamlit run app.py
```

## Requirements

- Nextflow (>=23.04.0)
- Docker
- Python 3.8+

All bioinformatics tools (FastQC, BWA, Samtools, bcftools) run inside Docker containers — zero manual installation required.

## Project Structure

```
├── main.nf                 # Nextflow pipeline entry point
├── nextflow.config         # Pipeline configuration
├── app.py                  # Streamlit dashboard
├── bin/
│   └── filter_drugs.py     # CIViC drug interaction lookup
├── data/
│   ├── ref/                # Reference genome (chr22 subset)
│   └── input/              # Test FASTQ reads
└── results/                # Pipeline output
```

## Screenshots

![Dashboard - Main View](assets/dashboard_main.png)
*Interactive dashboard showing variant consequences and drug associations.*

![Drug Report](assets/drug_report.png)
*Structured drug association report with CIViC references.*

## Output

- `results/variants/` — Called variants in VCF format
- `results/report/` — Drug association report (JSON + CSV)
- Streamlit dashboard — Interactive visual report

## What Makes This Different

- **Pharmacogenomics focus** — not just variant calling, but clinical actionability
- **Fully containerized** — 100% reproducible via Docker
- **Real drug database integration** — queries CIViC for FDA-approved drug matches
- **Interactive dashboard** — non-technical stakeholders can explore results
