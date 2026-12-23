"""Open the DuckDB file, waiting if another program is using it."""
import time

import duckdb


def connect_with_retry(path, wait=30):
    ## DuckDB lets only one program hold the file at a time — wait for our turn instead of failing
    deadline = time.time() + wait              ## when to give up
    while True:
        try:
            return duckdb.connect(str(path))
        except (duckdb.IOException, duckdb.BinderException):
            if time.time() >= deadline:        ## out of time — report the real error
                raise
            time.sleep(0.2)
