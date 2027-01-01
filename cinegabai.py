"""CineGabAI command-line entry point."""
import sys
from pathlib import Path


def main():
    # Offline inventory also works without the platform-specific journal lock.
    if sys.argv[1:2] == ['--cameras']:
        sys.path.insert(0, str(Path(__file__).resolve().parent / 'skills/resolve-colorist/scripts'))
        from camera_inventory import main as inventory
        return inventory(sys.argv[2:])
    from travel_agent import main as run
    return run()


if __name__ == '__main__':
    raise SystemExit(main())
