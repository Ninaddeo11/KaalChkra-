from alembic import context

from backend.db import Base, engine

with engine.begin() as conn:
    context.configure(connection=conn, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
