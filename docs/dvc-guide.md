# Dataset reproduction
Use DVC 3.67.1 on PATH alongside the project interpreter. Run `dvc repro --force`
twice and compare the generated fixture-definition.json and dvc.lock. The stage
uses the existing generator, serializes records in stable key order and records
the profile, input digest, row count and content SHA-256. Only metadata goes to Git.
For local storage use `dvc remote add --local scratch ../inventra-dvc-cache`.
Do not upload production data.

For a published fictional bundle run
`python deployment/scripts/dataset.py data/features/synthetic/BUNDLE` with the
actual folder name. The existing verifier validates Parquet hashes, size and row
count. Preserve the entire original manifests, including version, run ID, source,
schema, creation date, provenance, split boundaries, labels and quality. Keep the
database registration alongside these files. After inspecting the directory for
extraneous files, copy only verified fictional files into a separate local DVC
workspace and use `dvc add BUNDLE`. Restore into staging and compare manifests
before making a bundle available. DVC checkout alone cannot recreate registry IDs.
