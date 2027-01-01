from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app, follow_redirects=False)
CHECK = {"run_id": "R-0", "n": 0, "kind": "CONNECTION_CHECK", "at": "2027-01-01T23:00:00+06:00"}
KEY = {"Authorization": "Bearer test-key"}


def test_connection_check_is_answered() -> None:
    assert client.post("/events", json=CHECK, headers=KEY).status_code == 200


def test_wrong_or_missing_key_is_refused() -> None:
    assert client.post("/events", json=CHECK).status_code == 401
    assert client.post("/events", json=CHECK, headers={"Authorization": "Bearer no"}).status_code == 401


def test_we_never_redirect_the_city() -> None:
    assert client.post("/events/", json=CHECK, headers=KEY).status_code == 404


def test_an_event_we_did_not_save_is_not_confirmed() -> None:
    """TODO(A): replace this when events are saved."""
    event = CHECK | {"run_id": "R-1", "n": 9, "kind": "RUN_ENDED"}
    assert client.post("/events", json=event, headers=KEY).status_code == 503
