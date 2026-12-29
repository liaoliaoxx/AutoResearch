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
    # Commander drains stderr privately; only allowlisted categories may leave it.
    proc = subprocess.Popen(sys.argv[2:], start_new_session=True)
    try:
        os.write(2, f'\nAR_PI_PID={proc.pid}\n'.encode('ascii'))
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
