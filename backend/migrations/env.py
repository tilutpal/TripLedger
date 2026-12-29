from alembic import context
from app.config import URL
from app.models import Base
from sqlalchemy import create_engine


def run():
    if context.is_offline_mode():
        context.configure(url=URL,target_metadata=Base.metadata,literal_binds=True)
        with context.begin_transaction():
            context.run_migrations()
    else:
        with create_engine(URL).connect() as connection:
            context.configure(connection=connection,target_metadata=Base.metadata,compare_type=True,render_as_batch=URL.startswith("sqlite"))
            with context.begin_transaction():
                context.run_migrations()
run()
