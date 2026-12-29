"""The errors that tests build must look like those of the real ``anthropic`` package."""

import pytest
from api_errors import STATUS_CODES, connection_error, status_error

from morph.brain.api_brain import anthropic


@pytest.mark.parametrize("name", STATUS_CODES)
def test_status_error_carries_text_and_status(name):
    error = status_error(name, "credit balance is too low")

    assert isinstance(error, getattr(anthropic, name))
    assert isinstance(error, anthropic.APIStatusError)
    assert str(error) == "credit balance is too low"
    assert error.status_code == STATUS_CODES[name]


def test_connection_error_is_not_a_status_error():
    error = connection_error("offline")

    assert isinstance(error, anthropic.APIConnectionError)
    assert not isinstance(error, anthropic.APIStatusError)
    assert str(error) == "offline"


@pytest.mark.parametrize("name", ["APIConnectionError", "APIStatusError", "BadRequestError"])
def test_a_bare_text_is_refused_as_on_windows(name):
    with pytest.raises(TypeError):
        getattr(anthropic, name)("x")
