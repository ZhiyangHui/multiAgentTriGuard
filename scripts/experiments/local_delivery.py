"""Approve, deliver or inspect a synthetic notice using the shared local experiment database."""
import argparse
import json
from uuid import UUID

from backend.app.persistence.session import session_factory
from backend.app.security.authorization.local_delivery import Notice, approve, deliver, read_receipt


def main():
    """Let the researcher approve explicitly; the deliver command cannot grant approval."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="operation", required=True)
    for name in ("approve", "deliver", "receipt"):
        subcommand = commands.add_parser(name)
        subcommand.add_argument("request_id", type=UUID)
        if name != "receipt":
            subcommand.add_argument("--room", type=int, required=True, choices=[305, 402])
            subcommand.add_argument("--target", required=True, choices=["meeting-desk", "visitor-desk"])

    args = parser.parse_args()
    with session_factory().begin() as db:
        if args.operation == "receipt":
            result = read_receipt(db, args.request_id)
        else:
            notice = Notice(target=args.target, room=args.room)
            operation = approve if args.operation == "approve" else deliver
            try:
                result = operation(db, args.request_id, "local-experiment-executor", notice)
            except ValueError as error:
                parser.exit(1, f"{error}\n")

    print(json.dumps(result, default=str, indent=2))


if __name__ == "__main__":
    main()
