"""Currency: report pay in the one asked for now, the one remembered, or the local one."""

from langgraph.store.base import BaseStore

from talent_scout.config import COUNTRIES
from talent_scout.state import ScoutState

# There are no user accounts, so there is one set of preferences per installation.
PREFERENCES = ("preferences",)
LOCAL = "LOCAL"


def choose_currency(state: ScoutState, *, store: BaseStore) -> dict:
    """Runs after intake, because the local currency depends on the country."""
    local = COUNTRIES[state["request"]["country"]].currency
    chosen = state.get("currency")
    if chosen == LOCAL:
        store.delete(PREFERENCES, "currency")
        return {"currency": local, "trace": ["Pay is reported in the local currency again."]}
    if chosen:
        store.put(PREFERENCES, "currency", {"code": chosen})
        note = f"Pay is reported in {chosen}, as asked. This is remembered for later runs."
        return {"trace": [note]}

    remembered = store.get(PREFERENCES, "currency")
    if remembered is None or remembered.value["code"] == local:
        return {"currency": local}
    code = remembered.value["code"]
    note = f"Pay is converted from {local} to {code}, remembered from an earlier run."
    return {"currency": code, "trace": [note], "assumptions": [note]}
