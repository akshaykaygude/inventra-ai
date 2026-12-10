"""Shared metric arithmetic."""

from decimal import Decimal


def ratio(numerator, denominator):
    if numerator is None or denominator is None or denominator == 0:
        return None
    return Decimal(numerator) / Decimal(denominator)


def growth(current, prior):
    return None if prior is None else ratio(current - prior, prior)
