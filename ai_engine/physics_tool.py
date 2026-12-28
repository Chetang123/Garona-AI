from ai_engine.physics_engine import induced_emf, newton_second_law, ohms_law, projectile


def calculate_newton(force: float, force_unit: str, mass: float, mass_unit: str,
                     acceleration: float, acceleration_unit: str) -> dict:
    """Solve F = m a. Give two known quantities. For the unknown one,
    pass 0 and an empty unit string.

    Units: force N or kN; mass kg or g; acceleration m/s^2 or cm/s^2.
    """
    pairs = [(force, force_unit), (mass, mass_unit),
             (acceleration, acceleration_unit)]
    result = newton_second_law(*[p if p[1] else None for p in pairs])
    print("CALCULATOR: newton", result.get("ok"))
    return result


def calculate_projectile(speed: float, speed_unit: str,
                         angle_degrees: float) -> dict:
    """Time of flight, maximum height and range of a projectile launched
    from level ground with no air resistance, using g = 9.81 m/s^2.
    Do not use it for other situations. speed_unit is m/s or km/h.
    """
    result = projectile(speed, speed_unit, angle_degrees)
    print("CALCULATOR: projectile", result.get("ok"))
    return result


def calculate_ohms_law(voltage: float, voltage_unit: str, current: float,
                       current_unit: str, resistance: float,
                       resistance_unit: str) -> dict:
    """Solve V = I R. Give two known quantities. For the unknown one,
    pass 0 and an empty unit string.

    Units: V, mV or kV; A or mA; ohm or kohm.
    """
    pairs = [(voltage, voltage_unit), (current, current_unit),
             (resistance, resistance_unit)]
    result = ohms_law(*[p if p[1] else None for p in pairs])
    print("CALCULATOR: ohm", result.get("ok"))
    return result


def calculate_induced_emf(turns: int, flux_change: float, flux_unit: str,
                          time: float, time_unit: str) -> dict:
    """Average induced EMF magnitude in a coil.
    flux_change is per turn, in Wb or mWb. time_unit is s or ms.
    """
    result = induced_emf(turns, flux_change, flux_unit, time, time_unit)
    print("CALCULATOR: emf", result.get("ok"))
    return result


def calculate_tunneling(energy_eV: float, barrier_eV: float,
                        width_nm: float) -> dict:
    """Probability that an ELECTRON tunnels through a rectangular barrier,
    only when its energy is below the barrier height.
    """
    from ai_engine.physics_engine import tunneling
    result = tunneling(energy_eV, barrier_eV, width_nm)
    print("CALCULATOR: tunneling", result.get("ok"))
    return result
