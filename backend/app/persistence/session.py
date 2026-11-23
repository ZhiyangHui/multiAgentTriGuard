# Share the connection pool across requests while giving each transaction its own session.
from functools import lru_cache

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend.app.core.config import get_settings


@lru_cache
def session_factory():
    """每个进程共享连接池和会话工厂，获取连接时检查其可用性。

    Share a pool and session factory per process, checking connections before reuse.
    """
    # Check idle connections before reuse so a restarted database does not leave a stale connection in use.
    engine = create_engine(
        get_settings().database_url, pool_pre_ping=True, pool_size=5, max_overflow=5
    )
    return sessionmaker(engine, expire_on_commit=False)
