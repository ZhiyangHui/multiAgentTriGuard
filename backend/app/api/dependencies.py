# Bind each HTTP request to the shared experiment scope and a short-lived database session.
from backend.app.persistence.session import session_factory


def owner() -> str:
    """Return the shared experiment scope, preserving existing tasks; this is not a user or Agent identity."""
    return "local-developer"


def session():
    """Provide a database session for one request and release it on exit."""
    with session_factory()() as db:
        yield db
