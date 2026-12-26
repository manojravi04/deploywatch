from sqlalchemy import create_engine

from alembic import context
from app.config import settings
from app.models import Base

# Tests pass their own URL so they never migrate the development database.
url = context.config.attributes.get("url", settings.database_url)

with create_engine(url).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
