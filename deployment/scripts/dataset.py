"""DVC definition and optional verification of a published fictional bundle."""

import hashlib
import json
import sys
from pathlib import Path


def main():
    if len(sys.argv) == 1:
        from inventra_ai.data_engineering.synthetic.generator import FIXTURE, generate

        sample = generate(FIXTURE)
        records = json.dumps(
            sample.records, default=str, sort_keys=True, separators=(",", ":")
        ).encode()
        config = Path("configs/data_engineering/example.toml")
        definition = {
            "record_count": sample.count,
            "records_sha256": hashlib.sha256(records).hexdigest(),
            "provenance": sample.provenance,
            "profile": "fixture",
            "source": "SYNTHETIC",
            "config_sha256": hashlib.sha256(
                config.read_bytes().replace(b"\r\n", b"\n")
            ).hexdigest(),
            "command": "python -m inventra_ai.data_engineering.cli synthetic "
            "--profile fixture",
        }
        Path("fixture-definition.json").write_bytes(
            json.dumps(definition, sort_keys=True).encode()
        )
        return
    from inventra_ai.data_engineering.datasets.artifacts import verify_bundle

    path = Path(sys.argv[1]).resolve()
    if not path.is_relative_to(Path("data/features/synthetic").resolve()):
        raise ValueError("Only fictional bundles are eligible")
    manifests = verify_bundle(path)
    for item in manifests:
        if item["source_type"] != "SYNTHETIC" or item["quality_status"] != "PASSED":
            raise ValueError("Source or quality mismatch")
    print(json.dumps(manifests, sort_keys=True))


if __name__ == "__main__":
    main()
