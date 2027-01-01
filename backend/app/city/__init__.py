"""Everything that talks to Byte City. Owner: A (rayhannn2003).

- events.py   the event API: save, then answer 200
- inbox.py    which run an event belongs to, and saving it once
- client.py   the HTTP client, with three kinds of failure. It is also the Brain's CityReader
- limiter.py  8 requests a second for each run, and money requests go first
- clock.py    the city's time
"""
