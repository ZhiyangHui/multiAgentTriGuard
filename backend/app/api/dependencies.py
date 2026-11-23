# Bind each HTTP request to the shared experiment scope and a short-lived database session.
from backend.app.persistence.session import session_factory


def owner() -> str:
    """返回共享实验空间标识，保留旧任务兼容性；不是用户或 Agent 身份。

    Return the shared experiment scope, preserving existing tasks; this is not a user or Agent identity.
    """
    return "local-developer"


def session():
    """为一次请求提供数据库会话，退出时释放连接。

    Provide a database session for one request and release it on exit.
    """
    with session_factory()() as db:
        yield db
