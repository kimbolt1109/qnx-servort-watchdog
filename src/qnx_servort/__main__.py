"""Module entry point so `python -m qnx_servort` behaves like the console script."""

from qnx_servort.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
