"""Everything that talks to Byte City. Owner: A (rayhannn2003).

To build here:
- events.py  save each event, then answer 200
- client.py  the HTTP client, with three kinds of failure: did not happen (503), may have happened
             (504 or our own timeout), refused (other 4xx). It also implements contracts.city.CityReader
- limiter.py 8 requests a second per run, and money requests go first
- clock.py   the city's time from the last event
"""
