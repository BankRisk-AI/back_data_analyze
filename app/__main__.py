"""Server startup:  python -m app serve [--host H] [--port P] [--reload]  |  python -m app worker.

Every other terminal command (init-db, import, panel, thesis runs, hypotheses) lives in scripts/.
"""
from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m app", description="EBA Analyst")
    sub = ap.add_subparsers(dest="cmd", required=True)
    serve = sub.add_parser("serve", help="start the HTTP API with every module")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")
    sub.add_parser("worker", help="start the job worker (loads staging tables, runs validations)")
    admin = sub.add_parser("create-admin", help="create an admin user; the password is asked on the terminal (never an argument)")
    admin.add_argument("--username", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "create-admin":
        return create_admin(a.username)
    from app.modules.auth.public import AuthConfigError, jwt_secret
    try:
        jwt_secret()                                  # the server and the worker refuse to start without a valid JWT_SECRET
    except AuthConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if a.cmd == "serve":
        import uvicorn
        uvicorn.run("app.main:app_from_env", factory=True, host=a.host, port=a.port, reload=a.reload)
    else:
        from app.worker import main as worker_main
        worker_main([])
    return 0


def create_admin(username: str) -> int:
    """Bootstrap of the first admin: password read with getpass (twice), policy-checked; no default users exist anywhere."""
    import getpass

    from app.core.config import get_schema
    from app.core.exceptions import AppError
    from app.modules.auth.public import bootstrap_admin

    password = getpass.getpass("Password (min 12 characters): ")
    if password != getpass.getpass("Repeat password: "):
        print("error: the passwords differ", file=sys.stderr)
        return 1
    try:
        user = bootstrap_admin(get_schema(), username, password)
    except AppError as exc:
        print(f"error: {exc.detail or exc.title}", file=sys.stderr)
        return 1
    print(f"admin '{user['username']}' created (user_id={user['user_id']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
