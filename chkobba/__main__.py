"""chkoun rbe7 — the Chkobba referee.

  python -m chkobba teach    1) show your 40 cards to the camera once (~3 min)
  python -m chkobba check    2) make sure every card gets a green label
  python -m chkobba play     3) play!

  python -m chkobba demo     watch the whole thing on a simulated table (no camera needed)
  python -m chkobba sim      bots playing in the terminal
  python -m chkobba bench    robustness tests

Add --help after any command for its options, e.g.  python -m chkobba play --help
"""
import sys

COMMANDS = {
    "teach": "chkobba.teach",
    "check": "chkobba.check",
    "play": "chkobba.app",
    "demo": "chkobba.demo",
    "sim": "chkobba.sim",
    "bench": "chkobba.bench",
}


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__)
        sys.exit(0 if len(sys.argv) < 2 else 1)
    import importlib
    mod = importlib.import_module(COMMANDS[sys.argv[1]])
    mod.main(sys.argv[2:])


if __name__ == "__main__":
    main()
