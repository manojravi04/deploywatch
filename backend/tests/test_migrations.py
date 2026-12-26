from alembic.config import Config
from sqlalchemy import Engine, inspect

from alembic import command


def test_models_match_migrations_and_downgrade_works(
    alembic_config: Config, engine: Engine
) -> None:
    command.check(alembic_config)  # Raises if a model changed without a migration.
    command.downgrade(alembic_config, "base")
    assert "monitors" not in inspect(engine).get_table_names()
    command.upgrade(alembic_config, "head")
    assert "monitors" in inspect(engine).get_table_names()
