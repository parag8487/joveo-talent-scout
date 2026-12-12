import pytest

from talent_scout.analysis.skills import find_skills, level_from_title, mentions, merge_skills


@pytest.mark.parametrize(
    "spellings, name",
    [
        (["Postgres", "PostgreSQL", "postgre sql"], "PostgreSQL"),
        (["PowerBI", "Power BI", "power-bi"], "Power BI"),
        (["k8s", "Kubernetes"], "Kubernetes"),
        (["ReactJS", "React.js", "react"], "React"),
        (["GitHub Action", "GitHub Actions", "Github Actions"], "GitHub Actions"),
    ],
)
def test_spellings_of_one_skill_become_one_name(spellings, name):
    assert merge_skills([[s] for s in [*spellings, name]]) == [[name]] * (len(spellings) + 1)


def test_a_skill_counts_once_per_ad():
    assert merge_skills([["Postgres", "PostgreSQL", "SQL"]]) == [["PostgreSQL", "SQL"]]


def test_different_skills_stay_apart():
    merged = merge_skills([["C", "C++", "C#", "Java", "JavaScript", "SQL", "MySQL"]])

    assert len(merged[0]) == 7


def test_an_unknown_skill_is_kept_under_its_usual_spelling():
    assert (
        merge_skills([["Sigma Computing"], ["sigma computing"], ["Sigma Computing"]])
        == [["Sigma Computing"]] * 3
    )


def test_blank_skills_are_dropped():
    assert merge_skills([["", " - ", "SQL"]]) == [["SQL"]]


def test_a_skill_must_be_in_the_ad():
    text = "You will use Power-BI and Node JS."

    assert mentions(text, "Power BI") and mentions(text, "node.js")
    assert not mentions(text, "Tableau")
    assert not mentions("A good driver", "R")
    assert not mentions("C++ developer", "C")


def test_the_model_may_use_another_spelling_than_the_ad():
    assert mentions("Postgres and k8s", "PostgreSQL")
    assert mentions("Postgres and k8s", "Kubernetes")
    assert not mentions("MySQL", "PostgreSQL")


def test_finds_known_skills_without_the_model():
    assert find_skills("SQL, Postgres and Power BI. Uses k8s.") == [
        "Kubernetes",
        "PostgreSQL",
        "Power BI",
        "SQL",
    ]


def test_everyday_words_are_not_skills():
    assert find_skills("You excel under pressure, react fast and go the extra mile.") == []
    assert find_skills("Strong Excel and React") == ["Excel", "React"]


@pytest.mark.parametrize(
    "title, role, level",
    [
        ("Senior Data Analyst", "Data Analyst", "senior"),
        ("Lead Data Analyst", "Data Analyst", "lead"),
        ("Junior Data Analyst", "Data Analyst", "entry"),
        ("Data Analyst", "Data Analyst", "unstated"),
        ("Product Manager", "Product Manager", "unstated"),
        ("Senior Product Manager", "Product Manager", "senior"),
        ("Staff Nurse", "Staff Nurse", "unstated"),
    ],
)
def test_a_word_in_the_role_itself_says_nothing_about_level(title, role, level):
    assert level_from_title(title, role) == level
