# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""The stand-in gateway takes the place of the one that Payments gives."""

from frappe.tests import UnitTestCase

from campit.tests.payment_gateway import CHECKOUT_URL, mock_gateway


class TestPaymentGateway(UnitTestCase):
	def test_payments_gives_the_stand_in(self):
		with mock_gateway() as controller:
			from payments.utils import get_payment_gateway_controller

			self.assertIs(get_payment_gateway_controller("Any Gateway"), controller)
			self.assertEqual(controller.get_payment_url(amount=20), CHECKOUT_URL)
