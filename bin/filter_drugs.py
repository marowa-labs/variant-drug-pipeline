#!/usr/bin/env python3
import sys
import json
import csv
import gzip
import time
import requests

VEP_API = "https://rest.ensembl.org"
CIVIC_API = "https://civicdb.org/api"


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


def annotate_vep(variants):
    if not variants:
        return []

    headers = {'Content-Type': 'application/json', 'Accept': 'application/json'}
    payload = {'variants': [v['input'] for v in variants]}

    try:
        resp = requests.post(
            f"{VEP_API}/vep/human/region",
            headers=headers,
            json=payload,
            timeout=30
        )
        if resp.status_code != 200:
            print(f"  VEP API error: {resp.status_code}")
            return variants

        results = resp.json()
        for i, result in enumerate(results):
            if i < len(variants):
                variants[i]['vep'] = result
                colocated = result.get('colocated_variants', [])
                if colocated:
                    variants[i]['existing_variant'] = colocated[0].get('id', '')
                most_severe = result.get('most_severe_consequence', '')
                variants[i]['consequence'] = most_severe
                trans_cons = result.get('transcript_consequences', [])
                genes = set()
                for tc in trans_cons:
                    if tc.get('gene_symbol'):
                        genes.add(tc['gene_symbol'])
                    if tc.get('gene_id'):
                        variants[i]['gene_id'] = tc['gene_id']
                variants[i]['genes'] = list(genes) if genes else []
    except Exception as e:
        print(f"  VEP API request failed: {e}")

    return variants


def query_civic(variant_name, gene_name):
    params = {
        'count': 5,
        'identifier': variant_name,
        'entrez_symbol': True
    }
    try:
        resp = requests.get(
            f"{CIVIC_API}/variants",
            params=params,
            timeout=10
        )
        if resp.status_code == 200:
            data = resp.json()
            if data.get('total_count', 0) > 0:
                return data['records']
    except Exception:
        pass
    return []


def search_civic_by_gene(gene):
    try:
        resp = requests.get(
            f"{CIVIC_API}/genes",
            params={'name': gene, 'count': 3},
            timeout=10
        )
        if resp.status_code == 200:
            data = resp.json()
            return data.get('records', [])
    except Exception:
        pass
    return []


def main():
    if len(sys.argv) < 2:
        print("Usage: filter_drugs.py <vcf.gz> [sample_name]")
        sys.exit(1)

    vcf_path = sys.argv[1]
    sample = sys.argv[2] if len(sys.argv) > 2 else 'sample'

    print(f"[1/3] Parsing VCF: {vcf_path}")
    variants = parse_vcf(vcf_path)
    print(f"  Found {len(variants)} variants")

    print("[2/3] Annotating via Ensembl VEP REST API...")
    variants = annotate_vep(variants)

    print("[3/3] Querying CIViC drug database...")
    drug_matches = []
    for var in variants:
        genes = var.get('genes', [])
        existing_id = var.get('existing_variant', '')
        consequence = var.get('consequence', '')
        result = query_civic(existing_id, genes[0] if genes else '')
        if result:
            for rec in result:
                drug_matches.append({
                    'chrom': var['input'].split()[0],
                    'pos': var['input'].split()[1],
                    'ref': var['input'].split()[2],
                    'alt': var['input'].split()[3],
                    'gene': ', '.join(genes),
                    'variant_name': rec.get('name', ''),
                    'consequence': consequence,
                    'civic_id': rec.get('id', ''),
                    'civic_url': f"https://civicdb.org/variants/{rec.get('id', '')}"
                })
        for gene in genes:
            gene_recs = search_civic_by_gene(gene)
            for grec in gene_recs:
                drug_matches.append({
                    'chrom': var['input'].split()[0],
                    'pos': var['input'].split()[1],
                    'ref': var['input'].split()[2],
                    'alt': var['input'].split()[3],
                    'gene': gene,
                    'variant_name': f"{gene} gene",
                    'consequence': consequence,
                    'civic_id': grec.get('id', ''),
                    'civic_url': f"https://civicdb.org/genes/{grec.get('id', '')}/summary"
                })
        time.sleep(0.35)

    report = {
        'sample': sample,
        'total_variants': len(variants),
        'drug_matches_found': len(drug_matches),
        'results': drug_matches
    }

    json_path = f"{sample}_drug_report.json"
    csv_path = f"{sample}_drug_report.csv"

    with open(json_path, 'w') as f:
        json.dump(report, f, indent=2)

    if drug_matches:
        with open(csv_path, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=drug_matches[0].keys())
            w.writeheader()
            w.writerows(drug_matches)

    print(f"  Drug-associated entries: {len(drug_matches)}")
    print(f"  JSON: {json_path}")
    print(f"  CSV: {csv_path}")


if __name__ == '__main__':
    main()
