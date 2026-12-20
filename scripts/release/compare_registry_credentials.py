"""Compare existing credential aliases without displaying their values."""
import hmac
import os
import sys


def main():
    new_token = os.environ.get("NEW_TOKEN", "")
    old_token = os.environ.get("OLD_TOKEN", "")
    if not new_token or not old_token:
        print("Both registry credentials must be present.", file=sys.stderr)
        return 1
    if not hmac.compare_digest(new_token, old_token):
        print("Registry credential names resolve to different values.", file=sys.stderr)
        return 1
    print("Registry credential names resolve to the same non-empty value.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
