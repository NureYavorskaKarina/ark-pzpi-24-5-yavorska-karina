"""Metric and US customary units. The database always stores metric values."""

from app.models.enums import Units

LITERS_PER_US_GALLON = 3.785411784
SQUARE_FEET_PER_SQUARE_METER = 10.763910417

VOLUME_UNIT = {Units.METRIC: "L", Units.IMPERIAL: "gal"}
AREA_UNIT = {Units.METRIC: "m²", Units.IMPERIAL: "ft²"}
FLOW_UNIT = {Units.METRIC: "L/min", Units.IMPERIAL: "gal/min"}


def volume(liters: float | None, units: Units) -> float | None:
    if liters is None or units == Units.METRIC:
        return liters
    return round(liters / LITERS_PER_US_GALLON, 2)


def area(square_meters: float, units: Units) -> float:
    if units == Units.METRIC:
        return square_meters
    return round(square_meters * SQUARE_FEET_PER_SQUARE_METER, 1)


def temperature(celsius: float, units: Units) -> float:
    if units == Units.METRIC:
        return celsius
    return round(celsius * 9 / 5 + 32, 1)


def liters_from(value: float, units: Units) -> float:
    """Convert user input back to litres before it is stored."""
    return value if units == Units.METRIC else round(value * LITERS_PER_US_GALLON, 3)
