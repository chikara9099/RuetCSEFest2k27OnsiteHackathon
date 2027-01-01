"""The API behind the admin panel and the bank portal. Owner: C (bayazid33).

To build here:
- auth.py       sign up, sign in, sessions in the database, so a suspension works on the next click
- view_case.py  the only way a bank gets to see a case
- routes.py     thin routes: they check the login and return what a view function built
- seed.py       sample rows to build the pages on
"""
