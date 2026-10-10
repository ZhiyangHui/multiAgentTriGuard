import secrets

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.app.core.config import get_settings
from backend.app.persistence.session import session_factory

bearer = HTTPBearer(auto_error=False)


def owner(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> str:
    """核对开发令牌，返回宿主确定的身份；失败统一返回 401。

    Validate the development token and return the host-owned identity; reject failures with 401.
    """
    if credentials is None or not secrets.compare_digest(
        credentials.credentials.encode(), get_settings().api_token.get_secret_value().encode()
    ):
        raise HTTPException(401, "Invalid credentials", headers={"WWW-Authenticate": "Bearer"})
    return "local-developer"  # 这里只提供单用户开发身份，尚未实现多用户登录。 / Single-user development mode, not a multi-user login system.


def session():
    """为一次请求提供数据库会话，退出时释放连接。

    Provide a database session for one request and release it on exit.
    """
    with session_factory()() as db:
        yield db
