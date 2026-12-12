"""Validate the five-field cron subset shared with the n8n exports."""

import re

FIELD = re.compile(r"(\*|\d+(?:-\d+)?)(?:/(\d+))?")


def cron_expression(value):
    fields = value.split()
    ranges = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 6))
    if len(fields) != len(ranges):
        raise ValueError("Expected five cron fields")
    for field, (minimum, maximum) in zip(fields, ranges, strict=True):
        for part in field.split(","):
            match = FIELD.fullmatch(part)
            if match is None:
                raise ValueError("Unsupported cron syntax")
            bounds, step = match.groups()
            if step is not None and not 1 <= int(step) <= maximum - minimum + 1:
                raise ValueError("Invalid cron step")
            if bounds != "*":
                start, _, end = bounds.partition("-")
                if not minimum <= int(start) <= int(end or start) <= maximum:
                    raise ValueError("Cron value is out of range")
    return " ".join(fields)
