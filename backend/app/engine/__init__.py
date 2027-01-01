"""Makes what the Brain wants come true, exactly once. Owner: A (rayhannn2003).

To build here:
- loop.py      on any event or timer: load the case, call assess(), compare goals with what we sent, send the rest
- requests.py  save an action, send it, record the answer. After a lost answer, look before sending again
- timers.py    renew and confirm freezes, list ghost requests, sweep 4 city minutes before the end
- recovery.py  on start: read the inbox from our last event and run the loop for every open case
"""
