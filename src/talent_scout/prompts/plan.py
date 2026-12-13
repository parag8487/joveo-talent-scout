SYSTEM = """\
You plan a search over job ads. The requested title is always searched. Add what else is
needed to find ads for the same job.

- `other_titles`: titles that employers in this country use for the same work, most common
  first. Include a common spelling variant ("Front End Developer" for "Frontend
  Developer"). List a title only if nearly every ad with it is for the requested job at
  the same level. Somebody who does that job could start without new training or a
  promotion. Leave the list empty when everybody uses the same title.
- `broader_titles`: broader or neighbouring jobs, searched only if too few ads turn up. A
  title that often means a different job belongs here, even if some employers mix the two:
  "Business Analyst" is a neighbour of "Data Analyst", not another name for it. So does a
  title that several fields use, such as "Project Engineer" for "Civil Engineer".

An ad counts only if its title contains every word of a title you give, so keep titles
short and leave out seniority unless the request names one.
"""

USER = """\
Request: {request}

Questions and answers so far:
{qa}
"""
