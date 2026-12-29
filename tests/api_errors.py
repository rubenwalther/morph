"""Builds the errors of the ``anthropic`` package for tests.

The real package does not accept a bare text: a connection error takes keywords only, and a status
error also needs the response it came from. Tests that ignored this passed on machines without the
package and failed on Windows, where it is installed. Build every such error here.
"""

from __future__ import annotations

from types import SimpleNamespace

from morph.brain.api_brain import anthropic

STATUS_CODES = {
    "BadRequestError": 400,
    "AuthenticationError": 401,
    "PermissionDeniedError": 403,
    "RateLimitError": 429,
    "APIStatusError": 529,
}


def connection_error(message: str) -> Exception:
    """An error as it is raised when Claude cannot be reached."""
    return anthropic.APIConnectionError(message=message, request=_request())


def status_error(name: str, message: str) -> Exception:
    """An error as it is raised when Claude answers with a failure; ``name`` is its class."""
    status_code = STATUS_CODES[name]
    response = SimpleNamespace(status_code=status_code, headers={}, request=_request())
    error_class = getattr(anthropic, name)
    return error_class(message, response=response, body=None)


def _request() -> SimpleNamespace:
    """Stands in for the HTTP request, whose class differs between versions of the package."""
    return SimpleNamespace(method="POST", url="https://api.anthropic.com/v1/messages")
