from concurrent.futures import ThreadPoolExecutor

import pytest
from alembic import command
from sqlalchemy import insert, select
from sqlalchemy.orm import sessionmaker

from inventra_ai.automation import execution
from inventra_ai.automation import tables as t
from inventra_ai.automation.config import AutomationSettings
from inventra_ai.automation.workflows import WORKFLOWS, RunInput


@pytest.mark.postgresql
def test_durable_execution_and_webhook_replay(alembic_config, postgres_engine):
    from datetime import UTC, datetime
    from uuid import uuid4

    command.upgrade(alembic_config, "head")
    factory = sessionmaker(postgres_engine)
    workflow = WORKFLOWS["WF-001"]
    settings = AutomationSettings(_env_file=None, enabled=True)
    payload = RunInput(source="operational")
    try:
        disabled = execution.run(
            factory, settings, workflow, payload, "service:test", "disabled", "manual"
        )
        assert disabled["status"] == "SKIPPED"
        with factory.begin() as session:
            session.execute(
                insert(t.definitions).values(
                    id=uuid4(),
                    workflow=workflow.identifier,
                    enabled=True,
                    schedule=workflow.schedule,
                    updated_at=datetime.now(UTC),
                )
            )

        def submit():
            return execution.run(
                factory, settings, workflow, payload, "service:test", "same", "manual"
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _: submit(), range(2)))
        assert results[0]["id"] == results[1]["id"]
        completed = submit()
        assert completed["status"] == "COMPLETED"
        assert completed["result"] == {"items": [], "total": 0}
        with factory() as session:
            assert session.execute(
                select(t.events.c.kind)
                .where(t.events.c.run_id == completed["id"])
                .order_by(t.events.c.created_at, t.events.c.kind)
            ).scalars().all() == [
                "PENDING",
                "COMPLETED",
                "RUNNING",
            ]
        webhook = execution.run(
            factory,
            settings,
            workflow,
            payload,
            "service:test",
            "event-key",
            "webhook",
            "event-key",
        )
        assert webhook["status"] == "COMPLETED"
        with pytest.raises(execution.Conflict):
            execution.run(
                factory,
                settings,
                workflow,
                payload,
                "service:test",
                "event-key",
                "webhook",
                "event-key",
            )
    finally:
        command.downgrade(alembic_config, "base")
