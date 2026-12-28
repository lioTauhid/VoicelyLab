"""Runs another program for only as long as the process that asked for it lives.

    python -m kontholab.guard <program> <arguments>

"Stop" kills a model's process on the spot, so that process gets no chance to stop its own
helpers. But its end of this one's standard input closes with it, whatever happens to it, and
that is the sign to stop the program too.
"""

import os
import subprocess
import sys
import threading


def main() -> None:
    program = subprocess.Popen(sys.argv[1:], stdin=subprocess.DEVNULL)

    def stop_with_parent():
        while os.read(0, 1024):  # ends when the parent does. (sys.stdin would crash the exit below.)
            pass
        program.kill()

    threading.Thread(target=stop_with_parent, daemon=True).start()
    sys.exit(program.wait())


if __name__ == "__main__":
    main()
