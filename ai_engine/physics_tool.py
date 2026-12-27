from ai_engine.physics_engine import newton_second_law, projectile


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
