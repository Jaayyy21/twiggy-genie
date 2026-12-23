from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.config import settings

# Neon closes idle connections when it suspends; pool_pre_ping replaces dead ones before use.
engine = create_async_engine(settings.database_url, pool_pre_ping=True)
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)
