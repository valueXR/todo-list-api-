# Todo List API

A RESTful Todo List API built with **Python**, **FastAPI**, **Pydantic**, and **SQLite** (via **SQLAlchemy**).

## Project Structure

```text
.
├── main.py            # FastAPI app, lifespan setup, and global error handlers
├── database.py        # SQLAlchemy engine, session factory, and get_db dependency
├── models.py          # SQLAlchemy Todo ORM model
├── schemas.py         # Pydantic request/response and error schemas
├── routers/
│   ├── __init__.py
│   └── todos.py       # /todos CRUD routes
├── tests/
│   ├── __init__.py
│   └── test_todos.py  # pytest endpoint and error-handling tests
├── requirements.txt
└── README.md
```

## Setup

1. Create and activate a virtual environment:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

3. *(Optional)* Override the SQLite database location via `DATABASE_URL` (defaults to `sqlite:///./todos.db`):

   ```bash
   export DATABASE_URL="sqlite:///./todos.db"
   ```

## Running the Server

Start the FastAPI development server with Uvicorn:

```bash
uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

Interactive API documentation is automatically generated and available at:

- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- OpenAPI JSON: `http://localhost:8000/openapi.json`

## Running Tests

Run the pytest suite from the project root:

```bash
pytest
```

## Data Model

Each todo item has the following fields:

| Field         | Type              | Notes                                      |
| ------------- | ----------------- | ------------------------------------------ |
| `id`          | `integer`         | Auto-incrementing primary key              |
| `title`       | `string`          | Required, 1–200 characters, non-blank      |
| `description` | `string \| null`  | Optional                                   |
| `completed`   | `boolean`         | Defaults to `false`                        |
| `due_date`    | `datetime \| null`| Optional ISO-8601 timestamp                |
| `created_at`  | `datetime`        | UTC creation timestamp                     |
| `updated_at`  | `datetime`        | UTC last-updated timestamp                 |

## Consistent Error Format

All `4xx` and `5xx` errors return a uniform JSON envelope:

```json
{
  "error": {
    "code": "NOT_FOUND",
    "message": "Todo with id 999 not found",
    "status": 404,
    "details": []
  }
}
```

Validation errors (`422`) populate `details` with per-field messages:

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "Request validation failed",
    "status": 422,
    "details": [
      {
        "field": "body.title",
        "message": "String should have at most 200 characters",
        "type": "string_too_long"
      }
    ]
  }
}
```

## Example `curl` Commands

### Create a Todo (`POST /todos`) — `201 Created`

```bash
curl -s -X POST http://localhost:8000/todos \
  -H "Content-Type: application/json" \
  -d '{
    "title": "Buy groceries",
    "description": "Milk, eggs, and coffee beans",
    "due_date": "2026-12-31T18:00:00Z"
  }' | python3 -m json.tool
```

### List Todos (`GET /todos`) — `200 OK`

```bash
# List all todos (default limit=50, offset=0)
curl -s http://localhost:8000/todos | python3 -m json.tool

# Filter by completion status
curl -s "http://localhost:8000/todos?completed=false" | python3 -m json.tool

# Paginate results
curl -s "http://localhost:8000/todos?limit=10&offset=0" | python3 -m json.tool
```

### Get a Single Todo (`GET /todos/{id}`) — `200 OK` / `404 Not Found`

```bash
curl -s http://localhost:8000/todos/1 | python3 -m json.tool
```

### Partially Update a Todo (`PATCH /todos/{id}`) — `200 OK`

```bash
# Mark as completed
curl -s -X PATCH http://localhost:8000/todos/1 \
  -H "Content-Type: application/json" \
  -d '{"completed": true}' | python3 -m json.tool

# Clear an optional field
curl -s -X PATCH http://localhost:8000/todos/1 \
  -H "Content-Type: application/json" \
  -d '{"description": null}' | python3 -m json.tool
```

### Delete a Todo (`DELETE /todos/{id}`) — `204 No Content`

```bash
curl -i -X DELETE http://localhost:8000/todos/1
```
