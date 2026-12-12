"""Use bounded automation APIs and validate exports."""

import argparse
import json
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from inventra_ai.automation.config import AutomationSettings
from inventra_ai.automation.workflows import WORKFLOWS


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def validate_exports(directory):
    for workflow in WORKFLOWS.values():
        number = workflow.identifier[-2:]
        paths = sorted(directory.glob(f"{number}-*.json"))
        if len(paths) != 1:
            raise ValueError(f"Expected one export for {workflow.identifier}")
        data = json.loads(paths[0].read_text(encoding="utf-8"))
        if data["active"] is not False or not data["name"].startswith(
            workflow.identifier
        ):
            raise ValueError(f"Unexpected activation or name in {paths[0].name}")
        node_types = {node["type"] for node in data["nodes"]}
        if node_types != {
            "n8n-nodes-base.manualTrigger",
            "n8n-nodes-base.scheduleTrigger",
            "n8n-nodes-base.httpRequest",
            "n8n-nodes-base.if",
            "n8n-nodes-base.stopAndError",
        } or any("credentials" in node for node in data["nodes"]):
            raise ValueError(f"Unexpected nodes or credentials in {paths[0].name}")
    return {"validated": len(WORKFLOWS), "check": "static"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--source", choices=["operational", "synthetic"])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate-config")
    sub.add_parser("dispatch-email")
    exports = sub.add_parser("validate-exports")
    exports.add_argument("directory", type=Path)
    for name in (
        "workflows",
        "alerts",
        "notifications",
        "reports",
        "monitoring/summary",
    ):
        sub.add_parser(name)
    for name in ("inspect", "retry"):
        sub.add_parser(name).add_argument("run_id")
    run = sub.add_parser("run")
    run.add_argument("workflow", choices=WORKFLOWS)
    run.add_argument("--key", required=True)
    args = parser.parse_args()
    try:
        if args.command == "validate-config":
            AutomationSettings()
            result = {"valid": True}
        elif args.command == "dispatch-email":
            from inventra_ai.automation.notifications.dispatch import dispatch
            from inventra_ai.core.config import Settings
            from inventra_ai.db.session import create_db_engine, create_session_factory

            settings = AutomationSettings()
            if not settings.external_delivery:
                result = {"disabled": True, "attempted": 0}
            else:
                engine = create_db_engine(Settings())
                try:
                    result = dispatch(create_session_factory(engine), settings)
                finally:
                    engine.dispose()
        elif args.command == "validate-exports":
            result = validate_exports(args.directory)
        else:
            result = call_api(parser, args)
    except (ValueError, OSError, KeyError) as error:
        parser.exit(1, f"Automation command failed ({type(error).__name__})\n")
    print(json.dumps(result, indent=2))


def call_api(parser, args):
    token = os.getenv("INVENTRA_AUTOMATION_CLI_TOKEN")
    if not token:
        parser.error("Set INVENTRA_AUTOMATION_CLI_TOKEN with a short-lived Admin JWT")
    headers = {"Authorization": f"Bearer {token}"}
    method, body = "GET", None
    path = args.command
    if path == "run":
        if args.source is None:
            parser.error("Runs require --source")
        path = f"workflows/{args.workflow}/run"
        method = "POST"
        body = json.dumps({"source": args.source}).encode()
        headers.update(
            {"Content-Type": "application/json", "Idempotency-Key": args.key}
        )
    elif path in {"retry", "inspect"}:
        from uuid import UUID

        path, method = (
            (f"runs/{UUID(args.run_id)}/retry", "POST")
            if path == "retry"
            else (f"runs/{UUID(args.run_id)}", "GET")
        )
    elif path != "workflows":
        if args.source is None:
            parser.error("Select --source")
        path += "?" + urlencode({"source": args.source})
    request = Request(
        args.url.rstrip("/") + "/api/v1/automation/" + path,
        data=body,
        headers=headers,
        method=method,
    )
    try:
        with build_opener(NoRedirect).open(request, timeout=60) as response:
            return json.loads(response.read())
    except HTTPError as error:
        parser.exit(1, f"Automation API returned HTTP {error.code}\n")
    except URLError:
        parser.exit(1, "Automation API unavailable\n")


if __name__ == "__main__":
    main()
