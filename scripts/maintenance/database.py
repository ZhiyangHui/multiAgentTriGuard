"""Back up a local TriGuard PostgreSQL database or restore it to a new database."""

import argparse
import os
import re
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DB_USER = "triguard"


def database_name(value):
    """Accept a local database identifier so libpq cannot interpret it as a connection URL."""
    if not re.fullmatch(r"[a-z_][a-z0-9_]{0,62}", value):
        raise argparse.ArgumentTypeError("Use a lowercase database name of up to 63 characters.")
    return value


def postgres_command(container):
    """Select PostgreSQL client tools inside the requested container or the project service."""
    if container:
        return ["docker", "exec", "-i", "--", container]

    return [
        "docker",
        "compose",
        "--env-file",
        str(ROOT / ".env"),
        "-f",
        str(ROOT / "deploy/local/compose.yaml"),
        "exec",
        "-T",
        "postgres",
    ]


def backup(command, database, destination):
    """Publish a complete custom-format dump without replacing an earlier backup."""
    if os.path.lexists(destination):
        raise FileExistsError(f"Backup path already exists: {destination}")

    # A sibling temporary file keeps the eventual link on the same filesystem.
    # Only its owner can read it, including while pg_dump is still writing.
    with tempfile.NamedTemporaryFile(dir=destination.parent, prefix=".triguard-dump-") as draft:
        subprocess.run(
            [
                *command,
                "pg_dump",
                "-U",
                DB_USER,
                "--no-password",
                "--format=custom",
                "--no-owner",
                "--no-acl",
                "--dbname",
                database,
            ],
            stdin=subprocess.DEVNULL,
            stdout=draft,
            check=True,
        )
        os.fsync(draft.fileno())

        # Two backup commands racing for one name cannot overwrite each other's evidence.
        os.link(draft.name, destination)


def restore(command, archive, new_database):
    """Restore a trusted dump into a newly created database in one transaction."""
    with archive.open("rb") as stream:
        # Reject invalid headers before creating a database. Reuse the same open file
        # for the restore so replacing the path cannot silently select another backup.
        subprocess.run(
            [*command, "pg_restore", "--format=custom", "--list"],
            stdin=stream,
            stdout=subprocess.DEVNULL,
            check=True,
        )
        stream.seek(0)

        # CREATE DATABASE is the exclusive claim: an existing database always fails,
        # even when two researchers try to restore to the same name at the same time.
        subprocess.run(
            [
                *command,
                "createdb",
                "-U",
                DB_USER,
                "--no-password",
                "--maintenance-db=postgres",
                "--template=template0",
                new_database,
            ],
            stdin=subprocess.DEVNULL,
            check=True,
        )

        try:
            subprocess.run(
                [
                    *command,
                    "pg_restore",
                    "-U",
                    DB_USER,
                    "--no-password",
                    "--format=custom",
                    "--single-transaction",
                    "--no-owner",
                    "--no-acl",
                    "--dbname",
                    new_database,
                ],
                stdin=stream,
                check=True,
            )
        except subprocess.CalledProcessError as exc:
            # Keep the new target available for diagnosis. Never delete a database in cleanup.
            raise RuntimeError(
                f"Restore did not finish. Inspect the new database '{new_database}' "
                "before retrying with a fresh name."
            ) from exc


def main():
    """Run one explicit maintenance operation using the PostgreSQL tools in Docker."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--container", help="Use this PostgreSQL container instead of local Compose"
    )
    commands = parser.add_subparsers(dest="operation", required=True)

    dump = commands.add_parser("backup", help="Save one consistent database snapshot")
    dump.add_argument("archive", type=Path, help="New backup file in an existing directory")
    dump.add_argument("--database", type=database_name, default="triguard", help="Source database")

    recover = commands.add_parser("restore", help="Restore a trusted backup to a new database")
    recover.add_argument("archive", type=Path, help="Existing custom-format backup")
    recover.add_argument(
        "--new-database", required=True, type=database_name, help="Unused database name"
    )

    args = parser.parse_args()
    command = postgres_command(args.container)
    try:
        if args.operation == "backup":
            backup(command, args.database, args.archive)
            print(f"Backed up '{args.database}' to {args.archive}.")
        else:
            restore(command, args.archive, args.new_database)
            print(f"Restored {args.archive} to '{args.new_database}'.")
    except (OSError, subprocess.CalledProcessError, RuntimeError) as exc:
        parser.exit(1, f"{args.operation.capitalize()} failed: {exc}\n")


if __name__ == "__main__":
    main()
