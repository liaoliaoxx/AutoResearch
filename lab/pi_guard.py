"""POSIX watchdog for one Pi process group, independent of the Commander session."""

import os
import signal
import subprocess
import sys


def main():
    owner = int(sys.argv[1])
    stopping = False

    def stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, stop)
    if stopping or os.getppid() != owner:
        return 1
    # Only the PID goes to the controller's diagnostic pipe, never Pi diagnostics.
    proc = subprocess.Popen(sys.argv[2:], start_new_session=True, stderr=subprocess.DEVNULL)
    try:
        print(proc.pid, file=sys.stderr, flush=True)
        os.close(0)
        os.close(1)
        while not stopping and os.getppid() == owner:
            try:
                return proc.wait(timeout=0.2)
            except subprocess.TimeoutExpired:
                pass
        return 1
    finally:
        # Also remove group members left behind by a Pi that exited first.
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


if __name__ == '__main__':
    sys.exit(main())
