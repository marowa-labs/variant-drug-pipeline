#!/usr/bin/env python3
import json
import glob
import os
import streamlit as st
import pandas as pd

st.set_page_config(
    page_title="Variant Drug Pipeline - Clinical Report",
    page_icon="🧬",
    layout="wide"
)

st.title("🧬 Variant Drug Pipeline")
st.markdown("Clinical report of variant analysis and drug target identification")

report_dirs = glob.glob("results/report/*_drug_report.json")
st.sidebar.header("Select Report")
selected = None
if report_dirs:
    names = [os.path.basename(r) for r in report_dirs]
    chosen = st.sidebar.selectbox("Available reports", names)
    if chosen:
        selected = os.path.join("results/report", chosen)

col1, col2, col3 = st.columns(3)

if selected and os.path.exists(selected):
    with open(selected) as f:
        report = json.load(f)

    total = report.get('total_variants', 0)
    matches = report.get('drug_matches_found', 0)
    sample = report.get('sample', 'unknown')

    col1.metric("Total Variants", total)
    col2.metric("Drug-Associated Matches", matches)
    col3.metric("Sample", sample)

    results = report.get('results', [])
    if results:
        st.subheader("Drug Association Results")
        df = pd.DataFrame(results)
        st.dataframe(df, width='stretch')

        csv = df.to_csv(index=False).encode('utf-8')
        st.download_button(
            "Download CSV",
            csv,
            f"{sample}_drug_report.csv",
            "text/csv"
        )

        if 'consequence' in df.columns:
            st.subheader("Variant Consequences")
            cons_counts = df['consequence'].value_counts()
            st.bar_chart(cons_counts)

        if 'gene' in df.columns:
            st.subheader("Genes with Drug Associations")
            gene_counts = df['gene'].value_counts()
            st.bar_chart(gene_counts)

        if 'civic_url' in df.columns:
            st.subheader("CIViC References")
            for _, row in df.iterrows():
                gene = row.get('gene', '')
                var_name = row.get('variant_name', '')
                url = row.get('civic_url', '')
                if url:
                    st.markdown(f"- **{gene}**: [{var_name}]({url})")
    else:
        st.info("No drug associations found in this report.")
else:
    st.info("Run the pipeline first, then select a report from the sidebar.")
    st.markdown("""
    ### Quick Start
    ```bash
    nextflow run main.nf -profile standard
    streamlit run app.py
    ```
    """)
