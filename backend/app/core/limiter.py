"""Rate limiting configuration using SlowAPI."""

from slowapi import Limiter
from slowapi.util import get_remote_address

# Rate limiting disabled to not interfere with tests
limiter = Limiter(key_func=get_remote_address, default_limits=["1000000/hour"], enabled=False)
