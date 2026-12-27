import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OPERATIONS = {"differentiate": "differentiate",
              "integrate": "integrate_indefinite",
              "solve": "solve_polynomial"}


def run_calculation(operation, expression, variable="x", timeout=8):
    if operation not in OPERATIONS:
        return {"ok": False, "error": "Unsupported operation."}
    try:
        request = json.dumps({"operation": operation,
                              "expression": expression,
                              "variable": variable})
        done = subprocess.run(
            [sys.executable, "-m", "ai_engine.safe_runner"],
            input=request, capture_output=True, text=True,
            timeout=timeout, cwd=ROOT)
        return json.loads(done.stdout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "Calculation took too long."}
    except (OSError, TypeError, ValueError):
        return {"ok": False, "error": "Calculation failed."}


def _worker():
    from ai_engine import math_engine
    request = json.load(sys.stdin)
    function = getattr(math_engine, OPERATIONS[request["operation"]])
    print(json.dumps(function(request["expression"], request["variable"])))


if __name__ == "__main__":
    _worker()
