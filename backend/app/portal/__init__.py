"""The API behind the admin panel and the bank portal. Owner: C (bayazid33).

- auth.py       sign up, sign in, sessions in the database, so a suspension works on the next click
- records.py    reads what the worker saved about cases
- view_case.py  the only way anybody gets to see a case
- *_routes.py   thin routes: they check who is asking and return what a view function built
- shapes.py     the JSON types, the same as in the frontend
- setup.py      the five banks and the first admin, at every deployment
- seed.py       sample rows to build the pages on
"""
