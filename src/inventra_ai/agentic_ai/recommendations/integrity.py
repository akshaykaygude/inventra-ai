"""Fingerprints for operational evidence that must survive an approval pause."""

import hashlib
import json


def fingerprint(data):
    packed = json.dumps(data, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(packed).hexdigest()
