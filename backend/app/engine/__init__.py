"""Makes what the Brain wants come true, exactly once. Owner: A (rayhannn2003).

- loop.py        every active run: events in order, alarms on time, one task for each case
- happenings.py  writes one event of the city into the case file
- advance.py     the loop of one case: compare the goals with what we sent, and send the rest
- requests.py    save a request, send it, record the answer
- results.py     what a result changes, and what became of a request whose answer was lost
- recovery.py    after a start: read missed events, and settle what was interrupted
- timers.py      alarms on the city's clock
- closing.py     the honest end of a case when the run is almost over
"""
