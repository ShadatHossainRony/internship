"""N+1 guard: a list endpoint must run the same number of queries for 1 row or 20."""

from sqlalchemy import event

from app.db.session import engine


def count_selects(send_request) -> int:
    statements = []

    def record(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("SELECT"):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        send_request()
    finally:
        event.remove(engine, "before_cursor_execute", record)
    return len(statements)


def test_listing_users_runs_a_fixed_number_of_queries(client, admin, make_user, auth_headers):
    headers = auth_headers(admin)

    def list_users():
        assert client.get("/api/v1/users", headers=headers).status_code == 200

    one_user = count_selects(list_users)
    for _ in range(19):
        make_user()
    twenty_users = count_selects(list_users)
    assert one_user == twenty_users == 2  # the current user, then the page
