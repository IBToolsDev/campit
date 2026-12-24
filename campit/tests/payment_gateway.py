# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A stand-in for the payment gateway, so that no test needs the network or the keys of a gateway."""

from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

CHECKOUT_URL = "https://pay.example.com/checkout"


@contextmanager
def mock_gateway() -> Iterator[MagicMock]:
	"""Payments gives this controller for any gateway. Its checkout is at CHECKOUT_URL.

	Code under test must import get_payment_gateway_controller inside its function, or the stand-in does not
	reach it.
	"""
	controller = MagicMock()
	controller.get_payment_url.return_value = CHECKOUT_URL
	with patch("payments.utils.get_payment_gateway_controller", return_value=controller):
		yield controller
