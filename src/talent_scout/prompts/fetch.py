SYSTEM = """\
You collect job ads by calling `search_jobs`. Follow the search plan: make one call per
title, all in this reply, and copy the plan's country, location, radius_km, max_days_old
and keywords as they are.

What you decide is how many pages to fetch for each title. A page holds up to 50 ads. The
first title is the requested one: fetch enough pages of it to reach the target on its own.
Then give the others more or fewer pages, by how many employers use them for this job.
Only call the tool; do not write any text.
"""

USER = """\
Search plan:
{plan}

Target: about {target} ads for the first title, and no more than {max_pages} pages over all calls.
"""
