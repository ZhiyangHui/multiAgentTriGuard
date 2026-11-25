# Configure Alembic for offline SQL rendering or transactional migrations on a live connection.
from alembic import context
from sqlalchemy import create_engine, pool

from backend.app.core.config import get_settings
from backend.app.persistence.models.task import Base

url = get_settings().database_url

if context.is_offline_mode():
    context.configure(url=url, target_metadata=Base.metadata, literal_binds=True)

    # Let Alembic delimit the generated transaction in offline SQL.
    with context.begin_transaction():
        context.run_migrations()
else:
    # A migration process uses one short-lived connection and needs no retained pool.
    engine = create_engine(url, poolclass=pool.NullPool)

    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)

        with context.begin_transaction():
            context.run_migrations()
