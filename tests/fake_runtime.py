"""Stands in for setting up the runtime: the real program with a few small libraries, and problems on demand."""

import json
import os
import time

from kontholab import runtime


def try_out(report):
    for step in range(1, 5):
        time.sleep(1 if "slow" in task else 0.01)
        report(step / 5)
    if "crash" in task:
        os._exit(9)
    if "broken" in task:
        raise ImportError("DLL load failed while importing _C")


task = os.environ.get("FAKE_TASK", "")
runtime.libraries = lambda: tuple(runtime.Library(*one) for one in json.loads(os.environ["FAKE_LIBRARIES"]))
runtime._pythons_own = frozenset
runtime._try_out = try_out
runtime.main()
