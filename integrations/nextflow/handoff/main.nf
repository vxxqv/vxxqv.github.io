params {
    baseline: Path
    candidate: Path
    policy: Path
}

process CHECK_METADATA {
    cache false

    input:
    path baseline, stageAs: 'baseline'
    path candidate, stageAs: 'candidate'
    path policy, stageAs: 'policy.json'
    path runner, stageAs: 'run_check.py'

    output:
    path 'metadata'

    script:
    'python3 run_check.py metadata'
}

process CHECK_COUNTS {
    cache false

    input:
    path baseline, stageAs: 'baseline'
    path candidate, stageAs: 'candidate'
    path runner, stageAs: 'run_check.py'

    output:
    path 'counts'

    script:
    'python3 run_check.py counts'
}

workflow {
    main:
    if (!params.baseline.isDirectory() || !params.candidate.isDirectory() || !params.policy.isFile()) {
        error 'Supply two exported directories and a metadata policy file'
    }
    if (workflow.outputDir.resolve('metadata').exists() || workflow.outputDir.resolve('counts').exists()) {
        error 'Use a new output directory for each handoff'
    }
    runner = projectDir.resolve('run_check.py')
    metadata_report = CHECK_METADATA(params.baseline, params.candidate, params.policy, runner)
    counts_report = CHECK_COUNTS(params.baseline, params.candidate, runner)

    publish:
    metadata = metadata_report
    counts = counts_report
}

output {
    metadata {
        path '.'
        mode 'copy'
        overwrite false
    }
    counts {
        path '.'
        mode 'copy'
        overwrite false
    }
}
