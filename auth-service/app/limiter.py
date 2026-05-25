from slowapi import Limiter
from slowapi.util import get_remote_address

from .config import get_settings

# Single Limiter instance shared by both routes.py (decorators) and
# main.py (app.state.limiter + exception handler).
# Using get_settings() here ensures the storage_uri from config is picked up,
# so Redis-backed rate limiting works correctly with multiple replicas.
limiter = Limiter(
    key_func=get_remote_address,
    storage_uri=get_settings().rate_limit_storage_uri,
)
