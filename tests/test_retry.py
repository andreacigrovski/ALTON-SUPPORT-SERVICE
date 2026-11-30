import pytest
from unittest.mock import Mock, AsyncMock, patch

from app.services.model_client import _retry_model_call
from app.services.errors import TemporaryModelError, ModelUnavailable


@pytest.mark.asyncio
async def test_retry_recovers():
    operation = Mock(side_effect=[
        TemporaryModelError("Temporary failure"),
        "Success"
    ])

    with patch("app.services.model_client.asyncio.sleep", new_callable=AsyncMock):
        result = await _retry_model_call(operation)

    assert result == "Success"
    assert operation.call_count == 2


@pytest.mark.asyncio
async def test_retry_exhausted():
    operation = Mock(
        side_effect=TemporaryModelError("Service unavailable")
    )

    with patch("app.services.model_client.asyncio.sleep", new_callable=AsyncMock):
        with pytest.raises(TemporaryModelError):
            await _retry_model_call(operation)

    assert operation.call_count == 3


@pytest.mark.asyncio
async def test_permanent_error_not_retried():
    operation = Mock(
        side_effect=ModelUnavailable("Invalid API key")
    )

    with pytest.raises(ModelUnavailable):
        await _retry_model_call(operation)

    assert operation.call_count == 1
