"""Initialize the local SQLite database with the realistic 25-transaction fixture."""

from database import Database


if __name__ == "__main__":
    database = Database()
    database.initialize(seed=True)
    print(f"Seed database ready: {database.path}")
