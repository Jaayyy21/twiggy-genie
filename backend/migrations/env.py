from alembic import context
from sqlalchemy import create_engine

from app.config import settings
from app.models import Base

# Migrations run one at a time from the command line, so a plain sync engine is enough.
engine = create_engine(settings.database_url)
with engine.connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
