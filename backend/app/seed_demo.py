"""Add the demo monitors to an empty database: python -m app.seed_demo"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import engine
from app.models import Monitor
from app.monitors import MonitorInput

DEMO_MONITORS = [
    {"name": "Demo service", "url": "http://demo:9000/"},
    {"name": "Flaky demo service", "url": "http://demo:9000/flaky"},
]


def seed(session: Session) -> None:
    if session.scalar(select(Monitor.id).limit(1)) is None:
        shared = {"interval_seconds": 30, "public": True}
        for fields in DEMO_MONITORS:
            session.add(
                Monitor(**MonitorInput.model_validate(shared | fields).model_dump(mode="json"))
            )
        session.commit()


if __name__ == "__main__":
    with Session(engine) as session:
        seed(session)
