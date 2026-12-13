import copy
import json

import pytest

from talent_scout import cli
from talent_scout.audit import audit
from talent_scout.graph import build_graph
from talent_scout.runner import start_run
from talent_scout.tools.offline import OfflineJobs
from tests.conftest import script


@pytest.fixture
def brief(make_deps):
    state = start_run(build_graph(make_deps(script())), "Data Analyst, Bangalore").state
    return copy.deepcopy(state["brief"])


def problems(brief):
    return [line for ok, line in audit(brief) if not ok]


def test_a_fresh_brief_passes(brief):
    assert len(audit(brief)) >= 8
    assert problems(brief) == []


def test_ads_that_name_no_skill_are_left_out_of_the_shares(make_deps):
    class HalfCutOff(OfflineJobs):
        def search(self, query):
            result = super().search(query)
            for posting in result.postings[::2]:
                posting["description"] = "About our company …"
            return result

    deps = make_deps(script())
    deps.jobs = HalfCutOff()
    brief = start_run(build_graph(deps), "Data Analyst, Bangalore").state["brief"]

    assert 0 < brief["metrics"]["ads_with_skills"] < brief["metrics"]["ads"]
    assert problems(brief) == []


def test_repeated_pay_is_recounted_the_same_way(make_deps):
    class OneBigEmployer(OfflineJobs):
        def search(self, query):
            result = super().search(query)
            for posting in result.postings[::3]:
                posting |= {"company": "Amazon", "salary_min": 9e5, "salary_max": 9e5}
            return result

    deps = make_deps(script())
    deps.jobs = OneBigEmployer()
    brief = start_run(build_graph(deps), "Data Analyst, Bangalore").state["brief"]

    assert brief["metrics"]["pay"]["offers"] < brief["metrics"]["pay"]["usable"]
    assert problems(brief) == []


def change_offers(brief):
    brief["metrics"]["pay"]["offers"] += 1


def change_recency(brief):
    brief["metrics"]["recency"]["last_7_days"] += 1


def change_top_employer(brief):
    brief["metrics"]["employers"]["top"][0]["ads"] += 1


def change_median(brief):
    brief["metrics"]["pay"]["median"] += 1000


def change_skill(brief):
    brief["metrics"]["skills"][0]["ads"] += 1


def change_ads_with_skills(brief):
    brief["metrics"]["ads_with_skills"] -= 1


def drop_posting(brief):
    brief["postings"].pop()


def change_band(brief):
    brief["recommendation"]["salary_band"]["low"] -= 5000


def change_counts(brief):
    brief["run_notes"]["counts"]["reposts"] += 1


def change_evidence(brief):
    skills = next(i for i in brief["insights"] if i["topic"] == "skills")
    skills["evidence"] = skills["evidence"].replace("%", "9%", 1)


def change_yearly_pay(brief):
    paid = next(p for p in brief["postings"] if p["pay"]["annual"])
    paid["pay"]["annual"] *= 2


def double_every_yearly_pay(brief):
    for posting in brief["postings"]:
        if posting["pay"]["annual"]:
            posting["pay"]["annual"] *= 2


@pytest.mark.parametrize(
    "tamper",
    [change_recency, change_top_employer, change_median, change_offers,
     change_skill, change_ads_with_skills, drop_posting, change_band,
     change_counts, change_evidence, change_yearly_pay, double_every_yearly_pay],
)  # fmt: skip
def test_any_changed_figure_is_found(brief, tamper):
    tamper(brief)

    assert problems(brief)


def test_audit_command(brief, tmp_path, capsys):
    path = tmp_path / "brief.json"
    path.write_text(json.dumps(brief), encoding="utf-8")
    assert cli.main(["--audit", str(path)]) == 0
    assert "All" in capsys.readouterr().out

    assert cli.main(["--audit", str(tmp_path / "missing.json")]) == 2
    assert "missing.json" in capsys.readouterr().err

    change_median(brief)
    path.write_text(json.dumps(brief), encoding="utf-8")
    assert cli.main(["--audit", str(path)]) == 1
