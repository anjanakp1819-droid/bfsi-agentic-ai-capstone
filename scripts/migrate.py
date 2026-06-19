"""Run PostgreSQL DDL migrations (idempotent)."""
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

from plugins.postgresql import PostgreSQLPlugin


def main() -> None:
    pg = PostgreSQLPlugin()
    pg.connect()
    if pg._conn is None:
        print("ERROR: Could not connect to PostgreSQL. Check DATABASE_URL.")
        sys.exit(1)
    print("Migration complete — all tables created/verified.")
    pg.close()


if __name__ == "__main__":
    main()
