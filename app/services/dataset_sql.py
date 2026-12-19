"""Read-only SQL over one in-memory dataset, without filesystem access."""
import sqlite3
import time
import pandas as pd


def query_dataset(frame, query):
    if not isinstance(query, str) or len(query) > 10000:
        raise ValueError("SQL must contain at most 10000 characters")
    with sqlite3.connect(":memory:") as connection:
        frame.to_sql("data", connection, index=False)
        allowed = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_FUNCTION, sqlite3.SQLITE_RECURSIVE}
        def authorize(action, arg1, arg2, database, source):
            if action not in allowed or (action == sqlite3.SQLITE_READ and arg1 != "data"):
                return sqlite3.SQLITE_DENY
            if action == sqlite3.SQLITE_FUNCTION and arg2 in {"load_extension", "writefile", "readfile"}:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        connection.set_authorizer(authorize)
        deadline = time.monotonic() + 5
        connection.set_progress_handler(lambda: int(time.monotonic() > deadline), 1000)
        cursor = connection.execute(query)
        rows = cursor.fetchmany(1001)
        if len(rows) > 1000:
            raise ValueError("Query exceeds 1000 rows; add LIMIT 1000")
        return pd.DataFrame(rows, columns=[column[0] for column in cursor.description])
