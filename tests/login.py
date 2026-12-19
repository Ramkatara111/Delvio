"""Log a test client in (9d, D-094): every research endpoint needs a logged-in user."""
from fastapi.testclient import TestClient


def log_in(client: TestClient, username: str = "tester", password: str = "test password 123") -> TestClient:
    """Sign up `username` (or log in if it exists); the client then sends the login cookie."""
    response = client.post("/api/auth/signup", json={"username": username, "password": password})
    if response.status_code == 400 and "taken" in response.text:
        response = client.post("/api/auth/login", json={"username": username, "password": password})
    assert response.status_code in (200, 201), response.text
    return client
