import math
import pint

UREG = pint.UnitRegistry()
UNITS = {"force": ("N", "kN"), "mass": ("kg", "g"),
         "acceleration": ("m/s^2", "cm/s^2"), "speed": ("m/s", "km/h")}
SI = {"force": "N", "mass": "kg", "acceleration": "m/s^2", "speed": "m/s"}


def _to_si(kind, value, unit):
    if type(value) not in (int, float) or not abs(value) <= 1e12:
        raise ValueError("Invalid number for " + kind)
    if unit not in UNITS[kind]:
        raise ValueError("Unsupported unit for " + kind)
    return UREG.Quantity(value, unit).to(SI[kind]).magnitude


def newton_second_law(force=None, mass=None, acceleration=None):
    """Give exactly two of these as (value, unit)."""
    try:
        given = {"force": force, "mass": mass, "acceleration": acceleration}
        v = {k: _to_si(k, *q) for k, q in given.items() if q is not None}
        if len(v) != 2:
            raise ValueError("Give exactly two quantities.")
        if "mass" in v and v["mass"] <= 0:
            raise ValueError("Mass must be positive.")
        if "force" not in v:
            name, value = "force", v["mass"] * v["acceleration"]
        elif "mass" not in v:
            name, value = "mass", v["force"] / v["acceleration"]
            if value <= 0:
                raise ValueError("Force and acceleration must have the same sign.")
        else:
            name, value = "acceleration", v["force"] / v["mass"]
        return {"ok": True, "quantity": name, "value": value,
                "unit": SI[name], "formula": "F = m a"}
    except (ValueError, TypeError, ZeroDivisionError) as error:
        return {"ok": False, "error": str(error)}


def projectile(speed, speed_unit, angle_degrees):
    """Level ground, no air resistance, g = 9.81 m/s^2."""
    try:
        u = _to_si("speed", speed, speed_unit)
        if u <= 0 or not 0 < angle_degrees <= 90:
            raise ValueError("Need speed > 0 and angle from 0 to 90 degrees.")
        g, a = 9.81, math.radians(angle_degrees)
        t = 2 * u * math.sin(a) / g
        h = (u * math.sin(a)) ** 2 / (2 * g)
        r = u ** 2 * math.sin(2 * a) / g

        def height(at):
            return u * math.sin(a) * at - g * at ** 2 / 2

        if not (math.isclose(height(t), 0, abs_tol=1e-9 * max(1, h))
                and math.isclose(height(t / 2), h, rel_tol=1e-9)
                and math.isclose(u * math.cos(a) * t, r,
                                 rel_tol=1e-9, abs_tol=1e-9)):
            raise ValueError("Verification failed.")
        return {"ok": True, "time_of_flight_s": t, "max_height_m": h,
                "range_m": r,
                "assumptions": "Level ground, no air resistance, g = 9.81 m/s^2"}
    except (ValueError, TypeError) as error:
        return {"ok": False, "error": str(error)}


UNITS.update({"voltage": ("V", "mV", "kV"), "current": ("A", "mA"),
              "resistance": ("ohm", "kohm"), "flux": ("Wb", "mWb"),
              "time": ("s", "ms")})
SI.update({"voltage": "V", "current": "A", "resistance": "ohm",
           "flux": "Wb", "time": "s"})


def ohms_law(voltage=None, current=None, resistance=None):
    """Give exactly two of these as (value, unit)."""
    try:
        given = {"voltage": voltage, "current": current, "resistance": resistance}
        v = {k: _to_si(k, *q) for k, q in given.items() if q is not None}
        if len(v) != 2:
            raise ValueError("Give exactly two quantities.")
        if "voltage" not in v:
            name, value = "voltage", v["current"] * v["resistance"]
        elif "current" not in v:
            name, value = "current", v["voltage"] / v["resistance"]
        else:
            name, value = "resistance", v["voltage"] / v["current"]
        if v.get("resistance", value if name == "resistance" else 0) <= 0:
            raise ValueError("Resistance must be positive.")
        return {"ok": True, "quantity": name, "value": value,
                "unit": SI[name], "formula": "V = I R"}
    except (ValueError, TypeError, ZeroDivisionError) as error:
        return {"ok": False, "error": str(error)}


def induced_emf(turns, flux_change, flux_unit, time, time_unit):
    """Average EMF magnitude from Faraday's law."""
    try:
        if type(turns) not in (int, float) or turns < 1 or turns != int(turns):
            raise ValueError("Turns must be a positive whole number.")
        flux = _to_si("flux", flux_change, flux_unit)
        seconds = _to_si("time", time, time_unit)
        if seconds <= 0:
            raise ValueError("Time must be positive.")
        return {"ok": True, "average_emf_V": abs(turns * flux / seconds),
                "formula": "|EMF| = N |change in flux| / time"}
    except (ValueError, TypeError, OverflowError) as error:
        return {"ok": False, "error": str(error)}
