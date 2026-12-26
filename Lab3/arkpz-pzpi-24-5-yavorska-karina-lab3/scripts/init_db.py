"""Create collections, validators and indexes.

Usage: ``python -m scripts.init_db`` (safe to run repeatedly).
"""

from app.core.config import get_settings
from app.db.client import get_database
from app.db.schema import init_database


def main() -> None:
    names = init_database(get_database())
    print(f"Database '{get_settings().db_name}' is ready: {', '.join(names)}")


if __name__ == "__main__":
    main()
