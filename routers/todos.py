from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from database import get_db
from models import Todo, utc_now
from schemas import ErrorResponse, TodoCreate, TodoResponse, TodoUpdate

router = APIRouter(prefix="/todos", tags=["Todos"])

NOT_FOUND_RESPONSE = {
    404: {"model": ErrorResponse, "description": "Todo not found"},
}
VALIDATION_ERROR_RESPONSE = {
    422: {"model": ErrorResponse, "description": "Validation error"},
}


def _get_todo_or_404(db: Session, todo_id: int) -> Todo:
    """Fetch a todo by primary key or raise a 404 HTTPException."""
    todo = db.get(Todo, todo_id)
    if todo is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Todo with id {todo_id} not found",
        )
    return todo


@router.post(
    "",
    response_model=TodoResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new todo",
    responses={**VALIDATION_ERROR_RESPONSE},
)
def create_todo(payload: TodoCreate, db: Session = Depends(get_db)) -> Todo:
    """Create a new todo item and persist it to SQLite."""
    todo = Todo(
        title=payload.title,
        description=payload.description,
        completed=payload.completed,
        due_date=payload.due_date,
    )
    db.add(todo)
    db.commit()
    db.refresh(todo)
    return todo


@router.get(
    "",
    response_model=list[TodoResponse],
    summary="List todos",
    responses={**VALIDATION_ERROR_RESPONSE},
)
def list_todos(
    completed: bool | None = Query(
        default=None,
        description="Optional filter by completion status (`true` or `false`).",
    ),
    limit: int = Query(
        default=50,
        ge=1,
        le=100,
        description="Maximum number of todos to return (1-100).",
    ),
    offset: int = Query(
        default=0,
        ge=0,
        description="Number of todos to skip before returning results.",
    ),
    db: Session = Depends(get_db),
) -> list[Todo]:
    """Retrieve a paginated list of todos, optionally filtered by completion status."""
    stmt = select(Todo)
    if completed is not None:
        stmt = stmt.where(Todo.completed == completed)

    # Order by primary key so pagination remains deterministic across inserts/updates.
    stmt = stmt.order_by(Todo.id.asc()).offset(offset).limit(limit)
    return list(db.scalars(stmt).all())


@router.get(
    "/{todo_id}",
    response_model=TodoResponse,
    summary="Get a single todo",
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_ERROR_RESPONSE},
)
def get_todo(todo_id: int, db: Session = Depends(get_db)) -> Todo:
    """Retrieve a single todo item by its ID."""
    return _get_todo_or_404(db, todo_id)


@router.patch(
    "/{todo_id}",
    response_model=TodoResponse,
    summary="Partially update a todo",
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_ERROR_RESPONSE},
)
def update_todo(
    todo_id: int,
    payload: TodoUpdate,
    db: Session = Depends(get_db),
) -> Todo:
    """Partially update fields on an existing todo item."""
    todo = _get_todo_or_404(db, todo_id)

    # Only apply fields explicitly provided in the PATCH payload so omitted fields
    # preserve their existing values while explicit `null` clears optional fields.
    updates = payload.model_dump(exclude_unset=True)
    if updates:
        for field, value in updates.items():
            setattr(todo, field, value)
        todo.updated_at = utc_now()
        db.commit()
        db.refresh(todo)

    return todo


@router.delete(
    "/{todo_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a todo",
    responses={**NOT_FOUND_RESPONSE, **VALIDATION_ERROR_RESPONSE},
)
def delete_todo(todo_id: int, db: Session = Depends(get_db)) -> Response:
    """Delete an existing todo item by its ID."""
    todo = _get_todo_or_404(db, todo_id)
    db.delete(todo)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
