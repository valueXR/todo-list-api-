from collections.abc import Generator
from datetime import datetime
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from database import Base, get_db
from main import app


@pytest.fixture()
def client() -> Generator[TestClient, None, None]:
    """Provide a TestClient backed by a fresh in-memory SQLite database per test."""
    test_engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()


def _assert_error_shape(
    payload: dict, expected_status: int, expected_code: str
) -> None:
    """Verify the response matches the consistent JSON error format."""
    assert set(payload.keys()) == {"error"}
    error = payload["error"]
    assert error["status"] == expected_status
    assert error["code"] == expected_code
    assert isinstance(error["message"], str) and len(error["message"]) > 0
    assert isinstance(error["details"], list)


def test_create_todo_minimal(client: TestClient) -> None:
    response = client.post("/todos", json={"title": "  Buy milk  "})
    assert response.status_code == 201

    data = response.json()
    assert isinstance(data["id"], int)
    assert data["title"] == "Buy milk"
    assert data["description"] is None
    assert data["completed"] is False
    assert data["due_date"] is None
    assert data["created_at"] is not None
    assert data["updated_at"] is not None


def test_create_todo_full_payload(client: TestClient) -> None:
    payload = {
        "title": "Submit quarterly report",
        "description": "Include Q4 metrics and projections",
        "completed": True,
        "due_date": "2026-12-31T18:30:00Z",
    }
    response = client.post("/todos", json=payload)
    assert response.status_code == 201

    data = response.json()
    assert data["title"] == payload["title"]
    assert data["description"] == payload["description"]
    assert data["completed"] is True
    assert datetime.fromisoformat(data["due_date"]) == datetime.fromisoformat(
        "2026-12-31T18:30:00+00:00"
    )


def test_create_todo_max_length_title(client: TestClient) -> None:
    title_200 = "a" * 200
    response = client.post("/todos", json={"title": title_200})
    assert response.status_code == 201
    assert response.json()["title"] == title_200


@pytest.mark.parametrize(
    "bad_payload",
    [
        {},
        {"title": ""},
        {"title": "    "},
        {"title": "x" * 201},
        {"title": "Valid", "completed": "not-a-boolean"},
        {"title": "Valid", "due_date": "not-a-date"},
    ],
)
def test_create_todo_validation_errors(
    client: TestClient, bad_payload: dict
) -> None:
    response = client.post("/todos", json=bad_payload)
    assert response.status_code == 422
    body = response.json()
    _assert_error_shape(body, 422, "VALIDATION_ERROR")
    assert len(body["error"]["details"]) >= 1


def test_create_todo_malformed_json(client: TestClient) -> None:
    response = client.post(
        "/todos",
        content="{invalid json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    _assert_error_shape(response.json(), 422, "VALIDATION_ERROR")


def test_list_todos_empty(client: TestClient) -> None:
    response = client.get("/todos")
    assert response.status_code == 200
    assert response.json() == []


def test_list_todos_filters_and_pagination(client: TestClient) -> None:
    items = [
        {"title": "Todo 1", "completed": False},
        {"title": "Todo 2", "completed": True},
        {"title": "Todo 3", "completed": False},
        {"title": "Todo 4", "completed": True},
        {"title": "Todo 5", "completed": False},
    ]
    for item in items:
        res = client.post("/todos", json=item)
        assert res.status_code == 201

    all_res = client.get("/todos")
    assert all_res.status_code == 200
    assert [t["title"] for t in all_res.json()] == [
        "Todo 1",
        "Todo 2",
        "Todo 3",
        "Todo 4",
        "Todo 5",
    ]

    completed_true = client.get("/todos?completed=true")
    assert completed_true.status_code == 200
    assert [t["title"] for t in completed_true.json()] == ["Todo 2", "Todo 4"]

    completed_false = client.get("/todos?completed=false")
    assert completed_false.status_code == 200
    assert [t["title"] for t in completed_false.json()] == [
        "Todo 1",
        "Todo 3",
        "Todo 5",
    ]

    paginated = client.get("/todos?limit=2&offset=1")
    assert paginated.status_code == 200
    assert [t["title"] for t in paginated.json()] == ["Todo 2", "Todo 3"]

    filtered_paginated = client.get("/todos?completed=false&limit=1&offset=1")
    assert filtered_paginated.status_code == 200
    assert [t["title"] for t in filtered_paginated.json()] == ["Todo 3"]


@pytest.mark.parametrize(
    "query",
    [
        "?completed=maybe",
        "?limit=0",
        "?limit=101",
        "?offset=-1",
    ],
)
def test_list_todos_invalid_query_params(client: TestClient, query: str) -> None:
    response = client.get(f"/todos{query}")
    assert response.status_code == 422
    _assert_error_shape(response.json(), 422, "VALIDATION_ERROR")


def test_get_todo_by_id(client: TestClient) -> None:
    created = client.post(
        "/todos",
        json={"title": "Read documentation", "description": "FastAPI guide"},
    ).json()

    response = client.get(f"/todos/{created['id']}")
    assert response.status_code == 200
    assert response.json()["id"] == created["id"]
    assert response.json()["title"] == "Read documentation"
    assert response.json()["description"] == "FastAPI guide"


def test_get_todo_not_found_and_invalid_id(client: TestClient) -> None:
    not_found = client.get("/todos/9999")
    assert not_found.status_code == 404
    _assert_error_shape(not_found.json(), 404, "NOT_FOUND")

    invalid_id = client.get("/todos/not-an-int")
    assert invalid_id.status_code == 422
    _assert_error_shape(invalid_id.json(), 422, "VALIDATION_ERROR")


def test_patch_todo_partial_update_and_clear_optional_fields(
    client: TestClient,
) -> None:
    created = client.post(
        "/todos",
        json={
            "title": "Initial title",
            "description": "Initial description",
            "completed": False,
            "due_date": "2026-12-31T12:00:00Z",
        },
    ).json()

    time.sleep(0.01)

    patch_completed = client.patch(
        f"/todos/{created['id']}", json={"completed": True}
    )
    assert patch_completed.status_code == 200
    updated = patch_completed.json()
    assert updated["title"] == "Initial title"
    assert updated["description"] == "Initial description"
    assert updated["completed"] is True
    assert updated["due_date"] is not None
    assert updated["created_at"] == created["created_at"]
    assert datetime.fromisoformat(updated["updated_at"]) > datetime.fromisoformat(
        created["updated_at"]
    )

    clear_optional = client.patch(
        f"/todos/{created['id']}",
        json={"description": None, "due_date": None, "title": "Renamed title"},
    )
    assert clear_optional.status_code == 200
    cleared = clear_optional.json()
    assert cleared["title"] == "Renamed title"
    assert cleared["description"] is None
    assert cleared["due_date"] is None
    assert cleared["completed"] is True

    noop_patch = client.patch(f"/todos/{created['id']}", json={})
    assert noop_patch.status_code == 200
    assert noop_patch.json()["title"] == "Renamed title"


@pytest.mark.parametrize(
    "bad_patch",
    [
        {"title": None},
        {"completed": None},
        {"title": ""},
        {"title": "   "},
        {"title": "z" * 201},
        {"due_date": "bad-date"},
    ],
)
def test_patch_todo_validation_errors(
    client: TestClient, bad_patch: dict
) -> None:
    created = client.post("/todos", json={"title": "Original"}).json()
    response = client.patch(f"/todos/{created['id']}", json=bad_patch)
    assert response.status_code == 422
    _assert_error_shape(response.json(), 422, "VALIDATION_ERROR")


def test_patch_todo_not_found(client: TestClient) -> None:
    response = client.patch("/todos/9999", json={"completed": True})
    assert response.status_code == 404
    _assert_error_shape(response.json(), 404, "NOT_FOUND")


def test_delete_todo(client: TestClient) -> None:
    created = client.post("/todos", json={"title": "Temporary task"}).json()
    todo_id = created["id"]

    delete_res = client.delete(f"/todos/{todo_id}")
    assert delete_res.status_code == 204
    assert delete_res.content == b""

    get_res = client.get(f"/todos/{todo_id}")
    assert get_res.status_code == 404
    _assert_error_shape(get_res.json(), 404, "NOT_FOUND")

    second_delete = client.delete(f"/todos/{todo_id}")
    assert second_delete.status_code == 404
    _assert_error_shape(second_delete.json(), 404, "NOT_FOUND")


def test_docs_and_openapi_available(client: TestClient) -> None:
    docs_res = client.get("/docs")
    assert docs_res.status_code == 200
    assert "Swagger UI" in docs_res.text

    openapi_res = client.get("/openapi.json")
    assert openapi_res.status_code == 200
    spec = openapi_res.json()
    assert "/todos" in spec["paths"]
    assert "/todos/{todo_id}" in spec["paths"]
