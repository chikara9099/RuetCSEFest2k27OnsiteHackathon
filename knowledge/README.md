# Knowledge

- `rules/`: the rule cards, one file for each bank. Written by C from the documents, checked against them by A
- `documents/`: text typed from scanned documents, which a program can't copy. `BC-C08` is the only one

The other 96 documents are not stored here. `load_library` reads them from the city's API, which has the same library on the Test Runner and the Evaluator.

Nothing here may fit only one test problem, person or account.

## A rule card

The fields are explained in `backend/app/answers/rule_cards.py`. Each card answers one question: what does this bank ask for, for this action and this amount?

Every card quotes its document. Loading stops if a quote is not in the document, so a typing mistake or a changed document can't pass unseen. The quotes prove that the words are there. A person must still check that the card says the same as the words.

## Load or update

Set `CITY_URL` and `CITY_KEY` in `.env`, start the database, then run:

```bash
docker compose exec api python -m app.answers.load_library
```

It is safe to run again: it updates the documents, and replaces the library's cards. Rule changes that belong to one run are left alone.
