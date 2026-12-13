"""Currency: the one set for this run, else named in the request, remembered, or local."""

from langgraph.store.base import BaseStore

from talent_scout.analysis.currency import PER_USD
from talent_scout.config import COUNTRIES
from talent_scout.state import ScoutState

# The command line has one set of preferences per installation. The web page has one per browser.
SHARED = "shared"
LOCAL = "LOCAL"


def choose_currency(state: ScoutState, *, store: BaseStore) -> dict:
    """Runs after intake, because the local currency depends on the country."""
    preferences = ("preferences", state.get("visitor", SHARED))
    local = COUNTRIES[state["request"]["country"]].currency
    chosen = state.get("currency")
    if chosen == LOCAL:
        store.delete(preferences, "currency")
        return {"currency": local, "trace": ["Pay is reported in the local currency again."]}
    if chosen:
        store.put(preferences, "currency", {"code": chosen})
        note = f"Pay is reported in {chosen}, as asked. This is remembered for later runs."
        return {"trace": [note]}

    # Wanting dollars for one request is not a preference, so this is not stored.
    if named := state["request"]["currency"]:
        if named in PER_USD:
            return {"currency": named, "trace": [f"Pay is reported in {named}, as requested."]}
        note = f"There is no exchange rate for {named} here, so pay is in {local}."
        return {"currency": local, "trace": [note], "assumptions": [note]}

    remembered = store.get(preferences, "currency")
    if remembered is None or remembered.value["code"] == local:
        return {"currency": local}
    code = remembered.value["code"]
    note = f"Pay is converted from {local} to {code}, remembered from an earlier run."
    return {"currency": code, "trace": [note], "assumptions": [note]}
