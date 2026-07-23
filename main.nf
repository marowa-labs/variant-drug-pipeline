#!/usr/bin/env nextflow
nextflow.enable.dsl=2

params.ref = "$projectDir/data/ref/genome.fasta"
params.input = "$projectDir/data/input/*{1,2}.fastq.gz"
params.outdir = "$projectDir/results"
params.publish_mode = 'copy'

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

    stub:
    """
    echo '<html>FASTQC stub</html>' > ${sample}_1_fastqc.html
    echo '<html>FASTQC stub</html>' > ${sample}_2_fastqc.html
    """
}

process BWA_ALIGN {
    tag "${sample}"
    container 'quay.io/biocontainers/bwa:0.7.17--hed695b0_7'
    publishDir "${params.outdir}/alignment", mode: params.publish_mode, pattern: "*.sam"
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

    stub:
    """
    touch ${sample}.sam
    """
}

process SAMTOOLS_SORT {
    tag "${sample}"
    container 'quay.io/biocontainers/samtools:1.15.1--h1170115_0'
    publishDir "${params.outdir}/alignment", mode: params.publish_mode, pattern: "*.sorted.bam*"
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

    stub:
    """
    touch ${sample}.sorted.bam ${sample}.sorted.bam.bai
    """
}

process BCFTOOLS_CALL {
    tag "${sample}"
    container 'quay.io/biocontainers/bcftools:1.15.1--h0ea216a_0'
    publishDir "${params.outdir}/variants", mode: params.publish_mode
    cpus 2

    input:
    tuple val(sample), path(bam), path(bai)
    path ref

    output:
    tuple val(sample), path("${sample}.vcf.gz"), path("${sample}.vcf.gz.csi")

    script:
    """
    bcftools mpileup -f ${ref} ${bam} | bcftools call -mv -Oz -o ${sample}.vcf.gz
    bcftools index ${sample}.vcf.gz
    """

    stub:
    """
    echo -e "#CHROM\\tPOS\\tID\\tREF\\tALT\\tQUAL\\tFILTER\\tINFO" | gzip > ${sample}.vcf.gz
    touch ${sample}.vcf.gz.csi
    """
}

process DRUG_LOOKUP {
    tag "${sample}"
    container 'python:3.11-slim'
    publishDir "${params.outdir}/report", mode: params.publish_mode

    input:
    tuple val(sample), path(vcf), path(idx)

    output:
    tuple val(sample), path("${sample}_drug_report.json"), path("${sample}_drug_report.csv")

    script:
    """
    pip install requests pandas -q
    python ${projectDir}/bin/filter_drugs.py ${vcf} ${sample}
    """

    stub:
    """
    echo '{"sample": "${sample}", "total_variants": 0, "drug_matches_found": 0}' > ${sample}_drug_report.json
    touch ${sample}_drug_report.csv
    """
}

workflow {
    ref = file(params.ref)

    log.info """=========================================
Variant Drug Pipeline
Reference: ${params.ref}
Input:     ${params.input}
Output:    ${params.outdir}
========================================="""

    read_pairs = Channel.fromFilePairs(params.input, flat: true)

    FASTQC(read_pairs)
    BWA_ALIGN(read_pairs, ref)
    SAMTOOLS_SORT(BWA_ALIGN.out)
    BCFTOOLS_CALL(SAMTOOLS_SORT.out, ref)
    DRUG_LOOKUP(BCFTOOLS_CALL.out)
}
