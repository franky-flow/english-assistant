"""Admin CLI.

python -m app.cli create-user alice --display-name Alice [--admin] [--cloud] [--level B2] [--lang en]
python -m app.cli set-password alice
python -m app.cli list-users
"""

import argparse
import asyncio
import getpass
import os
import sys

from sqlalchemy import select

from app.auth.security import hash_password
from app.config import get_settings
from app.db import Database
from app.models import CEFR, ExplainLang, User


def _read_password() -> str:
    # EA_PASSWORD allows non-interactive use (e.g. scripted setup); otherwise prompt twice.
    if pw := os.environ.get("EA_PASSWORD"):
        return pw
    if not sys.stdin.isatty():
        sys.exit(
            "No terminal to read the password from: run with `ssh -t` and `docker compose exec` from a real terminal."
        )
    pw = getpass.getpass("Password (min 10 chars): ")
    if pw != getpass.getpass("Repeat: "):
        sys.exit("Passwords do not match")
    return pw


async def _run(args: argparse.Namespace) -> None:
    db = Database(get_settings().database_url)
    try:
        async with db.sessions() as s:
            if args.cmd == "list-users":
                for u in (await s.scalars(select(User).order_by(User.id))).all():
                    flags = ",".join(
                        f
                        for f, on in (("admin", u.is_admin), ("cloud", u.cloud_allowed), ("disabled", not u.is_active))
                        if on
                    )
                    print(f"{u.id:>3}  {u.username:<20} {u.display_name:<20} {u.cefr_level} {u.explain_lang}  {flags}")
                return

            username = args.username.strip().lower()
            user = await s.scalar(select(User).where(User.username == username))
            if args.cmd == "create-user":
                if user:
                    sys.exit(f"User {username!r} already exists")
                pw = _read_password()
                if len(pw) < 10:
                    sys.exit("Password must be at least 10 characters")
                s.add(
                    User(
                        username=username,
                        password_hash=hash_password(pw),
                        display_name=args.display_name or username,
                        is_admin=args.admin,
                        cloud_allowed=args.cloud,
                        cefr_level=args.level,
                        explain_lang=args.lang,
                    )
                )
                await s.commit()
                print(f"Created {username!r}")
            elif args.cmd == "set-password":
                if not user:
                    sys.exit(f"No user {username!r}")
                pw = _read_password()
                if len(pw) < 10:
                    sys.exit("Password must be at least 10 characters")
                user.password_hash = hash_password(pw)
                await s.commit()
                print(f"Password updated for {username!r}")
    finally:
        await db.dispose()


def main() -> None:
    p = argparse.ArgumentParser(prog="python -m app.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user")
    c.add_argument("username")
    c.add_argument("--display-name")
    c.add_argument("--admin", action="store_true")
    c.add_argument("--cloud", action="store_true", help="allow 'deep' (cloud LLM) mode")
    c.add_argument("--level", choices=[x.value for x in CEFR], default=CEFR.B1.value)
    c.add_argument("--lang", choices=[x.value for x in ExplainLang], default=ExplainLang.es.value)
    sp = sub.add_parser("set-password")
    sp.add_argument("username")
    sub.add_parser("list-users")
    asyncio.run(_run(p.parse_args()))


if __name__ == "__main__":
    main()
