"""The rule book: which document allows a request, and what proof it needs. Owner: A (rayhannn2003).

Pure functions only: no network, no LLM, and never the notices table. The cards live in knowledge/rules/.

- next_step.py  from a goal to the next request
- in_force.py   which cards count after a rule change
"""
