"""
Create a staff account, or change an existing account's role. Run against a
database whose schema already exists (it's managed in Supabase —
docs/DATABASE_SCHEMA_MANAGEMENT.md):

    python create_admin.py <username>                  # new account, role "admin"
    python create_admin.py <username> --role orders    # new account, orders only
    python create_admin.py <username> --role admin     # existing account: change its role

Roles: "admin" (الإدارة) opens everything; "orders" (مسؤول أوردرات) opens
website orders and their returns only.

For a new account you'll be prompted for the password so it never appears in
shell history or process listings (e.g. `ps aux`). For scripted/CI use where a
prompt isn't possible, you may still pass the password as a second argument —
just be aware it will be visible in shell history and process listings on
that machine.
"""
import argparse
import getpass
import sys

from app.database import SessionLocal
from app import models, auth

MIN_PASSWORD_LENGTH = 10


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description="Create a staff account or change its role.")
    parser.add_argument("username")
    parser.add_argument("password", nargs="?", help="omit to be prompted securely")
    parser.add_argument("--role", choices=auth.STAFF_ROLES,
                        help='"admin" (everything) or "orders" (website orders only); default admin for a new account')
    return parser.parse_args(argv)


def read_password(args) -> str:
    if args.password is not None:
        print("Warning: passing the password as a CLI argument leaves it visible "
              "in shell history and process listings. Omit it to be prompted instead.",
              file=sys.stderr)
        password = args.password
    else:
        password = getpass.getpass("Password: ")
        confirm = getpass.getpass("Confirm password: ")
        if password != confirm:
            print("Passwords don't match.", file=sys.stderr)
            sys.exit(1)
    # New staff passwords only; existing staff sign in as before.
    if len(password) < MIN_PASSWORD_LENGTH:
        print(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.", file=sys.stderr)
        sys.exit(1)
    return password


def main(argv=None):
    args = parse_args(argv)
    db = SessionLocal()
    try:
        existing = db.query(models.User).filter(models.User.username == args.username).first()
        if existing:
            if args.role and args.role != existing.role:
                existing.role = args.role
                db.commit()
                print(f"User '{args.username}' is now '{args.role}'. It applies from their next page load.")
            else:
                print(f"User '{args.username}' already exists (role '{existing.role}').")
            return
        password = read_password(args)
        role = args.role or "admin"
        db.add(models.User(username=args.username, hashed_password=auth.hash_password(password), role=role))
        db.commit()
        print(f"Created user '{args.username}' with role '{role}'.")
    finally:
        db.close()


if __name__ == "__main__":
    main()
