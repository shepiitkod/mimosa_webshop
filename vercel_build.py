"""Vercel build step for production deployments.

Vercel runs collectstatic itself. On production builds this script:

1. applies database migrations against the direct (unpooled) connection;
2. one-time move from Render: when RENDER_DATABASE_URL is set, the old
   Render database is dumped and loaded here (see the load_render_dump
   command; it never overwrites existing accounts or other products and does
   nothing once the products are here). Remove RENDER_DATABASE_URL afterwards;
3. creates the first admin account if DJANGO_SUPERUSER_USERNAME,
   DJANGO_SUPERUSER_EMAIL and DJANGO_SUPERUSER_PASSWORD are set and that
   user doesn't exist yet. Remove DJANGO_SUPERUSER_PASSWORD from the project
   settings once you've logged in.

Preview builds never touch the database.
"""

import os
import subprocess
import sys


def manage(*args: str, database_url: str) -> int:
    env = dict(os.environ, DATABASE_URL=database_url)
    return subprocess.call([sys.executable, "manage.py", *args], env=env)


DUMP_FILE = "/tmp/render_dump.json"
DUMP_EXCLUDE = ["contenttypes", "auth.permission", "admin.logentry", "sessions"]


def restore_from_render(source_url: str, target_url: str) -> int:
    print("[vercel_build] Dumping data from Render")
    excludes = [arg for app in DUMP_EXCLUDE for arg in ("-e", app)]
    rc = manage(
        "dumpdata",
        "--natural-foreign",
        "--natural-primary",
        *excludes,
        "-o",
        DUMP_FILE,
        database_url=source_url,
    )
    if rc != 0:
        print("[vercel_build] dumpdata from Render failed")
        return rc
    print(f"[vercel_build] Dump size: {os.path.getsize(DUMP_FILE)} bytes")
    return manage("load_render_dump", DUMP_FILE, database_url=target_url)


def ensure_superuser(database_url: str) -> int:
    username = os.environ.get("DJANGO_SUPERUSER_USERNAME")
    if not (
        username
        and os.environ.get("DJANGO_SUPERUSER_EMAIL")
        and os.environ.get("DJANGO_SUPERUSER_PASSWORD")
    ):
        return 0

    code = (
        "import os\n"
        "from django.contrib.auth import get_user_model\n"
        "exists = get_user_model().objects.filter("
        "username=os.environ['DJANGO_SUPERUSER_USERNAME']).exists()\n"
        "raise SystemExit(10 if exists else 0)\n"
    )
    if manage("shell", "-c", code, database_url=database_url) == 10:
        print(f"[vercel_build] Admin '{username}' already exists: skipping")
        return 0

    print(f"[vercel_build] Creating admin '{username}'")
    return manage("createsuperuser", "--noinput", database_url=database_url)


def main() -> int:
    env = os.environ.get("VERCEL_ENV", "")
    if env != "production":
        print(f"[vercel_build] VERCEL_ENV={env or 'unset'}: skipping migrations")
        return 0

    database_url = os.environ.get("DATABASE_URL_UNPOOLED") or os.environ.get(
        "DATABASE_URL", ""
    )
    if not database_url:
        print("[vercel_build] No DATABASE_URL: skipping migrations")
        return 0

    print("[vercel_build] Running migrations")
    rc = manage("migrate", "--noinput", database_url=database_url)
    if rc != 0:
        return rc

    source_url = os.environ.get("RENDER_DATABASE_URL")
    if source_url:
        # A failed copy must not block the deploy: the site keeps working and
        # the next deploy tries again. The build log says what went wrong.
        if restore_from_render(source_url, database_url) != 0:
            print("[vercel_build] WARNING: Render restore did not complete")

    return ensure_superuser(database_url)


if __name__ == "__main__":
    sys.exit(main())
