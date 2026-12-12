"""Where runs and preferences are kept between starts of the program.

LangGraph has two kinds of memory. The checkpointer holds the state of one run, under its
thread id, which is what makes a pause possible. The store holds facts that outlive any
run, such as the currency the user wants.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.store.sqlite import SqliteStore

DEFAULT_FOLDER = Path(".talent-scout")


@contextmanager
def open_memory(folder: Path = DEFAULT_FOLDER) -> Iterator[tuple[SqliteSaver, SqliteStore]]:
    folder.mkdir(parents=True, exist_ok=True)
    # A file each: the two manage their transactions differently and would lock each other out.
    with (
        SqliteSaver.from_conn_string(str(folder / "runs.sqlite")) as checkpointer,
        SqliteStore.from_conn_string(str(folder / "preferences.sqlite")) as store,
    ):
        store.setup()
        yield checkpointer, store
