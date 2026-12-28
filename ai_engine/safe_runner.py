import multiprocessing as mp

from ai_engine import math_engine

OPERATIONS = {"differentiate": "differentiate",
              "integrate": "integrate_indefinite",
              "solve": "solve_polynomial",
              "definite": "integrate_definite",
              "limit": "find_limit"}


def _worker(connection, name, args):
    connection.send(getattr(math_engine, name)(*args))


def run_calculation(operation, expression, variable="x", timeout=30,
                    lower="", upper=""):
    if operation not in OPERATIONS:
        return {"ok": False, "error": "Unsupported operation."}
    args = [expression, variable]
    if operation == "definite":
        args += [lower, upper]
    elif operation == "limit":
        args += [lower]

    context = mp.get_context("fork")  # the copy already has SymPy loaded
    receive, send = context.Pipe(duplex=False)
    process = context.Process(target=_worker,
                              args=(send, OPERATIONS[operation], args))
    try:
        process.start()
        send.close()
        if not receive.poll(timeout):
            return {"ok": False, "error": "Calculation took too long."}
        return receive.recv()
    except (EOFError, OSError):
        return {"ok": False, "error": "Calculation failed."}
    finally:
        if process.pid is not None:
            process.kill()
            process.join()
        receive.close()
