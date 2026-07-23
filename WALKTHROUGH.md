# Walkthrough — Variant Drug Pipeline

## Table of Contents
1. [What This Pipeline Does](#1-what-this-pipeline-does)
2. [Project Structure](#2-project-structure)
3. [The Nextflow Pipeline (main.nf)](#3-the-nextflow-pipeline-mainnf)
4. [Configuration (nextflow.config)](#4-configuration-nextflowconfig)
5. [Drug Lookup Script (bin/filter_drugs.py)](#5-drug-lookup-script-binfilter_drugspy)
6. [Streamlit Dashboard (app.py)](#6-streamlit-dashboard-apppy)
7. [Data Preparation](#7-data-preparation)
8. [Docker & Reproducibility](#8-docker--reproducibility)
9. [Running the Pipeline](#9-running-the-pipeline)
10. [What to Show Recruiters](#10-what-to-show-recruiters)

---

## 1. What This Pipeline Does

A **variant analysis pipeline** takes raw DNA sequencing data (FASTQ files) and:

1. **Aligns** the reads to a human reference genome (figures out where each DNA fragment came from)
2. **Finds variants** — places where your sample differs from the reference (mutations)
3. **Annotates** those variants — what gene are they in? Do they change the protein?
4. **Matches to drugs** — are any of these variants known to predict response to an FDA-approved drug?

The final output is a **clinical report** showing which drugs might be relevant for that patient.

### Why This Is Useful

In cancer treatment, doctors can look at a patient's tumor DNA and find mutations that tell them which drugs will work. Instead of manually checking each mutation against databases, this pipeline automates the whole process.

---

## 2. Project Structure

```
├── main.nf                     # The pipeline — defines what runs and in what order
├── nextflow.config             # Settings — resource limits, Docker config, profiles
├── app.py                      # Streamlit dashboard — visual report
├── Dockerfile                  # Container definition for the dashboard
├── requirements.txt            # Python dependencies
├── bin/
│   └── filter_drugs.py         # Python script — the "secret sauce" (drug lookup)
├── data/
│   ├── ref/genome.fasta        # Small reference genome (chr22, ~40KB)
│   └── input/test_{1,2}.fastq.gz  # Test FASTQ reads
├── assets/                     # Screenshots for README
├── .github/workflows/ci.yml    # CI: runs linting + checks on every git push
├── .gitignore                  # Files git should ignore
├── README.md                   # Main documentation (what recruiters read)
└── WALKTHROUGH.md              # This file — explanation for you
```

### Key Design Principle: Separation of Concerns

Each file has one job:
- `main.nf` = **WHAT** to run and **WHEN** (the workflow orchestration)
- `nextflow.config` = **HOW** to run it (resources, containers)
- `bin/filter_drugs.py` = **THE BUSINESS LOGIC** (the actual analysis)
- `app.py` = **THE VISUALIZATION** (how results are presented)

This is a professional software engineering pattern. Recruiters notice this.

---

## 3. The Nextflow Pipeline (main.nf)

### What is Nextflow?

Nextflow is a workflow manager. Think of it like a conductor for an orchestra — it doesn't play the instruments itself, but it tells each musician when to start, what to play, and passes the sheet music to the next person.

Key concepts:
- **Process** = one step (e.g., "run FastQC on these files")
- **Channel** = a pipe that carries data between processes
- **Workflow** = the overall plan connecting processes together

### The Pipeline Line by Line

```nextflow
#!/usr/bin/env nextflow
nextflow.enable.dsl=2
```

- `#!/usr/bin/env nextflow` — makes the file executable
- `dsl=2` — uses the modern Nextflow syntax (DSL2). Think of it like Python 3 vs Python 2.

```nextflow
params.ref = "$projectDir/data/ref/genome.fasta"
params.input = "$projectDir/data/input/*{1,2}.fastq.gz"
params.outdir = "$projectDir/results"
params.publish_mode = 'copy'
```

**Parameters** — these are the "knobs" users can change when running the pipeline:
- `$projectDir` — always refers to the directory where `main.nf` lives
- `params.input` uses a glob pattern: `*{1,2}.fastq.gz` matches both `test_1.fastq.gz` and `test_2.fastq.gz`

You can override any param on the command line:
```bash
nextflow run main.nf --input "my_data/*_1.fastq.gz"
```

### Process 1: FASTQC

```nextflow
process FASTQC {
    tag "${sample}"
    container 'quay.io/biocontainers/fastqc:0.11.9--hdfd78af_1'
    publishDir "${params.outdir}/fastqc", mode: params.publish_mode

    input:
    tuple val(sample), path(read1), path(read2)

    output:
    path "${sample}_1_fastqc.html"
    path "${sample}_2_fastqc.html"

    script:
    """
    fastqc -o . ${read1} ${read2}
    """
}
```

What each part means:
- `tag "${sample}"` — labels the process in logs with the sample name
- `container '...'` — the Docker image to use (FastQC in this case)
- `publishDir` — copies final outputs to the results folder
- `input: tuple val(sample), path(read1), path(read2)` — expects 3 things: the sample name and the two FASTQ files
- `script: """ ... """` — the actual command that runs. `${read1}` gets replaced with the actual file path by Nextflow

**What FastQC does**: Takes raw sequencing reads and produces an HTML quality report. It checks things like:
- Are the read qualities good?
- Is there adapter contamination?
- Are there too many duplicate reads?

### Process 2: BWA_ALIGN

```nextflow
process BWA_ALIGN {
    container 'quay.io/biocontainers/bwa:0.7.17--hed695b0_7'
    cpus 2

    input:
    tuple val(sample), path(read1), path(read2)
    path ref

    output:
    tuple val(sample), path("${sample}.sam")

    script:
    """
    bwa index ${ref}
    bwa mem -t ${task.cpus} ${ref} ${read1} ${read2} > ${sample}.sam
    """
}
```

This does two things:
1. **`bwa index`** — indexes the reference genome (like creating an index for a textbook so you can find things quickly)
2. **`bwa mem`** — aligns the reads to the reference genome. `-t ${task.cpus}` uses 2 CPU threads.

**The SAM file**: A text format where each line is one read aligned to the genome. It shows:
- Which chromosome the read came from
- At what position
- How confidently it was aligned

**Why BWA-MEM?**: It's the industry standard for aligning short reads (100-300 base pairs). It's fast and accurate.

### Process 3: SAMTOOLS_SORT

```nextflow
process SAMTOOLS_SORT {
    container 'quay.io/biocontainers/samtools:1.15.1--h1170115_0'
    cpus 2

    input:
    tuple val(sample), path(sam)

    output:
    tuple val(sample), path("${sample}.sorted.bam"), path("${sample}.sorted.bam.bai")

    script:
    """
    samtools sort -@ ${task.cpus} -o ${sample}.sorted.bam ${sam}
    samtools index ${sample}.sorted.bam
    """
}
```

- **BAM** = Binary version of SAM (smaller, faster to read)
- **Sorting** = arranges reads by chromosome and position (needed for variant calling)
- **Indexing** = creates a `.bai` file that lets programs jump to specific positions quickly (like a skip-index in a PDF)

### Process 4: BCFTOOLS_CALL

```nextflow
process BCFTOOLS_CALL {
    container 'quay.io/biocontainers/bcftools:1.15.1--h0ea216a_0'

    input:
    tuple val(sample), path(bam), path(bai)
    path ref

    output:
    tuple val(sample), path("${sample}.vcf.gz")

    script:
    """
    bcftools mpileup -f ${ref} ${bam} | bcftools call -mv -Oz -o ${sample}.vcf.gz
    bcftools index ${sample}.vcf.gz
    """
}
```

This is the core bioinformatics step — **variant calling**.

- **`bcftools mpileup`** — looks at every position in the genome and counts what bases are in the reads
- **`bcftools call`** — decides if a position is a "real" variant or just a sequencing error

The `|` (pipe) connects them: output of mpileup flows directly into call.

**The VCF file** — the most important output. Each line is one variant:
```
CHROM  POS      ID  REF  ALT  QUAL  FILTER
22     16571500 .    A    G    30.1  PASS
```

This says: at position 16571500 on chromosome 22, the reference has an A but our sample has a G. Quality score 30.1 means we're confident.

### Process 5: DRUG_LOOKUP

```nextflow
process DRUG_LOOKUP {
    container 'python:3.11-slim'

    input:
    tuple val(sample), path(vcf), path(idx)

    output:
    tuple val(sample), path("${sample}_drug_report.json"), path("${sample}_drug_report.csv")

    script:
    """
    pip install requests pandas -q
    python ${projectDir}/bin/filter_drugs.py ${vcf} ${sample}
    """
}
```

This runs our custom Python script inside a Python Docker container. It:
1. Installs `requests` and `pandas` (needed for API calls and CSV output)
2. Runs `filter_drugs.py` with the VCF file
3. Produces a JSON and CSV report

### The Workflow — Tying It All Together

```nextflow
workflow {
    ref = file(params.ref)

    read_pairs = Channel.fromFilePairs(params.input, flat: true)

    FASTQC(read_pairs)
    BWA_ALIGN(read_pairs, ref)
    SAMTOOLS_SORT(BWA_ALIGN.out)
    BCFTOOLS_CALL(SAMTOOLS_SORT.out, ref)
    DRUG_LOOKUP(BCFTOOLS_CALL.out)
}
```

Think of this as a factory assembly line:

```
FASTQ → FASTQC ─┬─→ BWA_ALIGN → SAMTOOLS_SORT → BCFTOOLS_CALL → DRUG_LOOKUP → JSON/CSV
                 │
                 └─→ FastQC reports
```

- **`fromFilePairs`** — scans the input directory and pairs files together (read1 + read2)
- **`.out`** — each process's output channel. `BWA_ALIGN.out` feeds into `SAMTOOLS_SORT`
- **`ref`** — the reference genome is passed to both `BWA_ALIGN` and `BCFTOOLS_CALL`

**Why this matters**: Nextflow automatically handles:
- **Parallelism** — multiple samples run simultaneously
- **Caching** — if you rerun with new data, completed steps are skipped
- **Failure recovery** — if one sample fails, others keep running

---

## 4. Configuration (nextflow.config)

```nextflow
docker {
    enabled = true
}

process {
    cpus = 2
    memory = '2 GB'
}

profiles {
    standard {
        docker.enabled = true
    }
    local {
        docker.enabled = false
    }
}

manifest {
    name = 'variant-drug-pipeline'
    mainScript = 'main.nf'
    nextflowVersion = '!>=23.04.0'
}
```

**Profiles** allow running the same pipeline in different environments:
- `-profile standard` → uses Docker (for your HPC/cloud deployment)
- `-profile local` → runs without Docker (for quick testing)

**`manifest`** — metadata that Nextflow displays and tools use. The `!>=23.04.0` means "this pipeline requires Nextflow 23.04.0 or higher."

---

## 5. Drug Lookup Script (bin/filter_drugs.py)

This is the **differentiator** — the part that makes your project stand out from a basic variant calling pipeline.

### What It Does

```
VCF → Parse variants → Annotate via Ensembl VEP API → Query CIViC database → JSON + CSV report
```

### Step 1: Parse the VCF

```python
def parse_vcf(path):
    variants = []
    opener = gzip.open if path.endswith('.gz') else open
    with opener(path, 'rt') as f:
        for line in f:
            if line.startswith('#'):
                continue
            parts = line.strip().split('\t')
            if len(parts) < 5:
                continue
            chrom = parts[0].replace('chr', '')
            pos = parts[1]
            ref = parts[3]
            alt = parts[4]
            variants.append({
                'input': f"{chrom} {pos} . {ref} {alt}"
            })
    return variants
```

- Skips header lines (starting with `#`)
- Extracts CHROM, POS, REF, ALT columns
- Formats them for the VEP API

### Step 2: Annotate via Ensembl VEP REST API

```python
def annotate_vep(variants):
    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
    payload = {'variants': [v['input'] for v in variants]}

    resp = requests.post(
        f"{VEP_API}/vep/human/region",
        headers=headers, json=payload, timeout=30
    )
```

This sends all variants to Ensembl's server in one batch request. The server returns:
- What gene each variant is in
- What the consequence is (missense? nonsense? synonymous?)
- Known variant IDs (like rs numbers)

**Why use the REST API instead of installing VEP locally?**
- VEP's database is ~30GB to download
- The API is free and always up-to-date
- It demonstrates API integration skills

### Step 3: Query CIViC Database

CIViC (Clinical Interpretations of Variants in Cancer) is a free database that links mutations to drugs. Example:
- EGFR L858R mutation → associated with gefitinib, erlotinib (lung cancer drugs)
- BRAF V600E → associated with vemurafenib (melanoma drug)

The script queries CIViC by variant name and gene name.

### Step 4: Output Results

```python
report = {
    'sample': sample,
    'total_variants': len(variants),
    'drug_matches_found': len(drug_matches),
    'results': drug_matches
}
```

Writes both JSON (for the dashboard) and CSV (for Excel).

---

## 6. Streamlit Dashboard (app.py)

Streamlit turns Python scripts into web apps. You don't need HTML, CSS, or JavaScript.

```python
st.title("🧬 Variant Drug Pipeline")
st.metric("Total Variants", total)
st.metric("Drug-Associated Matches", matches)
st.dataframe(df)
st.bar_chart(cons_counts)
```

### Key Features

1. **Sidebar** — select which sample report to view
2. **Metrics row** — quick summary numbers (total variants, matches)
3. **Data table** — interactive table with all results
4. **Bar charts** — visual breakdown by consequence type and gene
5. **Download button** — export results as CSV

### Why Streamlit?

- **Zero frontend code** — pure Python
- **Fast to build** — this dashboard is <100 lines
- **Impresses non-technical stakeholders** — they see a web app, not a terminal

---

## 7. Data Preparation

### Reference Genome

The nf-core test dataset provides a 40KB subset of human chromosome 22 (positions 16,570,000–16,610,000). This is tiny enough to test on any laptop.

### Test FASTQ Reads

These are real sequencing reads from the NA12878 (Genome in a Bottle) sample, but only the reads that map to our chr22 region. About 266,000 reads per file — enough to test the pipeline without gigabytes of data.

### Mock Variants

The `data/mock_variants.vcf` file is used for testing the drug lookup and dashboard without running the full pipeline. It has 5 synthetic variants that will be annotated by the VEP API.

---

## 8. Docker & Reproducibility

### Why Containers?

Imagine you write a pipeline on your computer, and it works perfectly. But when a recruiter or collaborator tries to run it, they get different results because they have different versions of BWA or Samtools installed.

**Docker solves this** by packaging the tool and its exact version together. When you run:
```bash
docker run quay.io/biocontainers/bwa:0.7.17--hed695b0_7 bwa mem ...
```

You get **exactly** BWA 0.7.17, every time, on every machine.

### The Container Images Used

| Process | Container | Size |
|---------|-----------|------|
| FastQC | `quay.io/biocontainers/fastqc:0.11.9` | ~500MB |
| BWA | `quay.io/biocontainers/bwa:0.7.17` | ~200MB |
| Samtools | `quay.io/biocontainers/samtools:1.15.1` | ~300MB |
| bcftools | `quay.io/biocontainers/bcftools:1.15.1` | ~300MB |
| Python | `python:3.11-slim` | ~120MB |

### How Nextflow + Docker Work Together

1. Nextflow reads the `container` directive in each process
2. It automatically pulls the image (if not already downloaded)
3. It mounts the data directories into the container
4. It runs the command inside the container
5. It copies the outputs back

The user doesn't need to know Docker commands — just `nextflow run main.nf`.

---

## 9. Running the Pipeline

### Full Pipeline (requires Docker)

```bash
nextflow run main.nf -profile standard
```

### Stub Mode (quick structure test)

```bash
nextflow run main.nf -stub -profile local
```

This runs all processes but replaces actual commands with stubs that just create the expected output files. Useful for:
- Testing the workflow structure
- CI/CD pipelines
- Quick validation before a real run

### Standalone Drug Lookup (no Nextflow needed)

```bash
python3 bin/filter_drugs.py data/mock_variants.vcf demo
```

### Dashboard Only (no Nextflow needed)

```bash
streamlit run app.py
```

---

## 10. What to Show Recruiters

### On Your GitHub README (already done ✅)

The README is the first thing recruiters see. It has:
- Pipeline architecture diagram (Mermaid flowchart)
- Clear step-by-step table
- Quick start commands
- Project structure
- "What Makes This Different" section

### In an Interview

1. **"Why Nextflow?"**
   - "It's the industry standard for bioinformatics pipelines. nf-core, the largest community pipeline project, uses Nextflow. It handles parallelization, caching, and Docker integration automatically."

2. **"What makes your pipeline different from a basic variant caller?"**
   - "Most student pipelines stop at VCF output. I added a pharmacogenomics layer that cross-references variants with CIViC, a real drug database, to find actionable drug targets. The output is an interactive clinical dashboard, not just a text file."

3. **"How did you ensure reproducibility?"**
   - "Each step runs in a versioned Docker container. No matter what machine you run on—your laptop, an HPC cluster, or the cloud—you get the same results. The `nextflow.config` has separate profiles for different environments."

4. **"What would you improve with more time?"**
   - "I'd add more databases (DGIdb, OncoKB) for broader drug coverage. I'd also add a workflow for matched tumor-normal pairs to detect somatic mutations more accurately."

### Keywords for Your LinkedIn

- Nextflow, DSL2, Workflow Management
- Docker, Containerization, Reproducibility
- BWA-MEM, Samtools, bcftools, Variant Calling
- REST API Integration (Ensembl VEP, CIViC)
- Streamlit, Data Visualization
- Pharmacogenomics, Precision Medicine
- GitHub Actions, CI/CD
