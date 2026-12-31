"""One scoped connection per operation on the job and quota database."""
from contextlib import closing, contextmanager
import sqlite3


@contextmanager
def transaction(path, *, uri=False):
    # The connection context commits or rolls back but does not close the file.
    # Always finish the transaction before releasing its connection.
    with closing(sqlite3.connect(path, uri=uri)) as db, db:
        yield db
