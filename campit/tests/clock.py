# This source code is freely given for the sake of the gospel (Matthew 10:8)
# and is licensed under MIT No Attribution (MIT-0).

"""A clock that stands still, for the tests of days, meals and midnight."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from frappe.utils import get_datetime, now_datetime


@contextmanager
def at(moment: datetime | str) -> Iterator[None]:
	"""Let it be *moment* for every module and thread that asks Frappe for the time or the day.

	Frappe's own `freeze_time` needs a package that not every bench has. A patch of `now_datetime` would miss each
	module that has imported it, so the function itself answers *moment*.
	"""
	before = now_datetime.__code__, now_datetime.__defaults__
	moment = get_datetime(moment)
	now_datetime.__code__, now_datetime.__defaults__ = (lambda moment: moment).__code__, (moment,)
	try:
		yield
	finally:
		now_datetime.__code__, now_datetime.__defaults__ = before
