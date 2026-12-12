SYSTEM = """\
You collect job ads by calling `search_jobs`. Follow the search plan: make one call per
title, all in this reply, and copy the plan's country, location, radius_km, max_days_old
and keywords as they are.

What you decide is how many pages to fetch for each title. A page holds up to 50 ads. Aim
for the target number of ads over all calls together, with more pages for the titles
employers use most. Only call the tool; do not write any text.
"""

USER = """\
Search plan:
{plan}

Target: about {target} ads in total, and no more than {max_pages} pages over all calls.
"""
