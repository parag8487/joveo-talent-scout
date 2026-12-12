import pytest

from talent_scout.analysis.postings import add_new, clean, title_matches


def ad(id_, title="Data Analyst", company="Acme", text="Reports for the sales team."):
    return {
        "id": id_,
        "title": title,
        "company": company,
        "location": "Bangalore",
        "description": text,
    }


@pytest.mark.parametrize(
    "searched, found",
    [
        ("Data Analyst", "Senior Data Analyst II - Remote"),
        ("Data Analyst", "DATA ANALYSTS (Power BI)"),
        ("Sr. Data Analyst", "Senior Data Analyst"),
        ("Director of Nursing", "Nursing Director"),
        ("Graduate Trainee", "Graduate Trainee, Finance"),
        ("Infirmière", "Infirmiere de nuit"),
    ],
)
def test_title_matches_when_every_searched_word_is_there(searched, found):
    assert title_matches(searched, found)


@pytest.mark.parametrize(
    "searched, found",
    [
        ("Data Analyst", "Data Engineer"),
        ("Head Chef", "Commis Chef"),
        ("Staff Nurse", "Dental Nurse"),
        ("Team Lead", "Team Member"),
        ("School Principal", "School Teacher"),
        ("Senior Data Analyst", "Data Analyst"),
    ],
)
def test_title_does_not_match_when_a_searched_word_is_missing(searched, found):
    assert not title_matches(searched, found)


def test_an_ad_returned_again_is_not_added_twice():
    known = add_new([], [ad("1"), ad("2")])

    assert [a["id"] for a in add_new(known, [ad("2"), ad("3")])] == ["1", "2", "3"]


def test_the_same_ad_under_a_new_id_is_a_repost():
    result = clean([ad("1"), ad("2"), ad("3", company="Globex")], ["Data Analyst"], cap=10)

    assert [a["id"] for a in result.postings] == ["1", "3"]
    assert result.reposts == 1


def test_two_openings_with_different_text_are_both_kept():
    result = clean([ad("1"), ad("2", text="Pricing models.")], ["Data Analyst"], cap=10)

    assert len(result.postings) == 2


def test_every_ad_is_counted_exactly_once():
    ads = [ad("1"), ad("2"), ad("3", title="Sales Executive"), ad("4", company="B"), ad("5", "x")]

    result = clean(ads, ["Data Analyst"], cap=1)

    assert (len(result.postings), result.reposts, result.off_topic, result.over_cap) == (1, 1, 2, 1)
    assert len(result.postings) + result.reposts + result.off_topic + result.over_cap == len(ads)


def test_an_off_topic_ad_becomes_relevant_once_its_title_is_searched():
    ads = [ad("1"), ad("2", title="Business Analyst")]

    assert clean(ads, ["Data Analyst"], cap=10).off_topic == 1
    assert clean(ads, ["Data Analyst", "Business Analyst"], cap=10).off_topic == 0
