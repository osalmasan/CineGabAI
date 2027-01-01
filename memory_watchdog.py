"""Cooperative macOS limits for Resolve. Never terminate an editor or render."""
import ctypes
from dataclasses import dataclass
from functools import wraps
import re
import shutil
import subprocess
import sys
import time


@dataclass(frozen=True)
class Reading:
    ram: float
    resolve: float
    swap: float
    free: float

    def reasons(self):
        limits = []
        if self.resolve >= self.ram * .8:
            limits.append(f"Resolve reached 80% of RAM ({self.ram * .8:.1f} GiB)")
        if self.swap >= 8:
            limits.append("swap used reached 8 GiB")
        if self.free < 15:
            limits.append("less than 15 GiB free on startup disk")
        return limits

    def __str__(self):
        return (f"GiB | Resolve {self.resolve:.1f} | RAM {self.ram:.1f} | "
                f"swap used {self.swap:.1f} | disk free {self.free:.1f}")


def _footprint():
    # RSS misses swapped graphics allocations. Darwin rusage_info_v0 has
    # a 16-byte UUID followed by ten uint64 fields (sys/resource.h).
    processes = subprocess.run(['/usr/bin/pgrep', '-x', 'Resolve'],
                               capture_output=True, text=True, timeout=3)
    if processes.returncode == 1:
        return 0
    processes.check_returncode()
    lib = ctypes.CDLL(None, use_errno=True)
    total = 0
    for pid in processes.stdout.split():
        info = (ctypes.c_uint64 * 12)()
        if lib.proc_pid_rusage(int(pid), 0, ctypes.byref(info)):
            raise OSError(ctypes.get_errno(), "Cannot read Resolve footprint")
        total += info[9]  # ri_phys_footprint
    return total / 2**30


def sample():
    if sys.platform != 'darwin':
        return None
    try:
        ram, swap = subprocess.check_output(
            ['/usr/sbin/sysctl', '-n', 'hw.memsize', 'vm.swapusage'],
            text=True, timeout=3).splitlines()
        used = re.search(r'\bused\s*=\s*(\d+(?:\.\d+)?)([KMGT])', swap)
        if not used:
            raise ValueError("Unknown swap format")
        gib = float(used[1]) * 1024 ** ('KMGT'.index(used[2]) - 2)
        return Reading(int(ram) / 2**30, _footprint(), gib,
                       shutil.disk_usage('/System/Volumes/Data').free / 2**30)
    except (OSError, ValueError, subprocess.SubprocessError, AttributeError) as exc:
        raise ValueError(f"Memory watchdog unavailable. Check before retrying. {exc}") from exc


def check():
    reading = sample()
    if reading and reading.reasons():
        raise ValueError(f"Pause new Resolve work. {reading}. "
                         + ', '.join(reading.reasons())
                         + ". Check active jobs and save work. Recheck with ./cinegabai memory.")
    return reading


def report(reading, previous=None, label=''):
    line = " ".join(filter(None, (time.strftime("%H:%M:%S"), label, str(reading))))
    if previous:
        line += (f" | change Resolve {reading.resolve - previous.resolve:+.1f}"
                 f" swap {reading.swap - previous.swap:+.1f} GiB")
        if reading.resolve - previous.resolve >= 4 or reading.swap - previous.swap >= 2:
            line += " | Rapid growth. Recheck after the job settles."
    return line


def monitored(operation):
    """Check before starting and report growth at the next safe boundary."""
    @wraps(operation)
    def run(*args, **kwargs):
        before = check()
        result = operation(*args, **kwargs)
        if before:
            after = sample()
            print(report(after, before, operation.__qualname__), file=sys.stderr)
            if after.reasons():
                raise ValueError("Operation returned. Inspect results before continuing. "
                                 + ', '.join(after.reasons()))
        return result
    return run


def status(watch=False):
    previous = None
    while True:
        reading = sample()
        if reading is None:
            raise ValueError("Resolve memory monitoring requires macOS")
        print(report(reading, previous), flush=True)
        if reading.reasons():
            raise ValueError("Pause new Resolve work. " + ', '.join(reading.reasons()))
        if not watch:
            return
        previous = reading
        time.sleep(5)
