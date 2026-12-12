"""Extract frontend field metadata from the live FastAPI contract."""

import json
from pathlib import Path

from inventra_ai.main import create_app

SCHEMA = create_app().openapi()
MODELS = SCHEMA["components"]["schemas"]
TARGET = Path(__file__).resolve().parents[1] / "src/lib/operations.json"


def definition(schema):
    if "$ref" in schema:
        return definition(MODELS[schema["$ref"].rsplit("/", 1)[-1]])
    alternatives = [
        item for item in schema.get("anyOf", ()) if item.get("type") != "null"
    ]
    if alternatives:
        if {item.get("type") for item in alternatives} == {"number", "string"}:
            return {"type": "decimal"}
        return definition(alternatives[0])
    return schema


def fields(schema, depth=0):
    schema = definition(schema)
    return [
        field(key, detail, key in schema.get("required", ()), depth)
        for key, detail in schema.get("properties", {}).items()
    ]


def field(name, schema, required, depth=0):
    shape = definition(schema)
    result = {
        "name": name,
        "kind": shape.get("format") or shape.get("type", "object"),
        "required": required,
    }
    if "enum" in shape:
        result["values"] = shape["enum"]
    if depth < 1 and shape.get("properties"):
        result["children"] = fields(shape, depth + 1)
    return result


def operation(spec):
    parameters = spec.get("parameters", [])
    content = spec.get("requestBody", {}).get("content", {})
    schema = (content.get("application/json") or {}).get("schema", {})
    raw_upload = spec["operationId"].startswith("upload_") and any(
        item["name"] == "filename" for item in parameters
    )
    return {
        "query": [
            field(item["name"], item["schema"], item.get("required", False))
            for item in parameters
            if item["in"] == "query"
        ],
        "path": [
            field(item["name"], item["schema"], True)
            for item in parameters
            if item["in"] == "path"
        ],
        "fields": (
            [{"name": "document", "kind": "binary", "required": True}]
            if raw_upload
            else fields(schema)
        ),
        "rawUpload": raw_upload,
        "idempotent": any(
            item["in"] == "header" and item["name"].lower() == "idempotency-key"
            for item in parameters
        ),
    }


def main():
    paths = {}
    for path, methods in SCHEMA["paths"].items():
        route = path.removeprefix("/api/v1")
        if "/service/" in route or "/webhooks/" in route or route == "/auth/login":
            continue
        paths[route] = {verb: operation(spec) for verb, spec in methods.items()}
    entries = (
        f"  {json.dumps(key)}: {json.dumps(value)}" for key, value in paths.items()
    )
    TARGET.write_text("{\n" + ",\n".join(entries) + "\n}\n", encoding="utf-8")


if __name__ == "__main__":
    main()
