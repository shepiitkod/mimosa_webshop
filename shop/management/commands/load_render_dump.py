"""Load a dumpdata file taken from the old Render database into this database.

Used once by vercel_build.py after the move to Vercel/Neon. Safe to run again:

- accounts that already exist here (same username) are kept as they are, so a
  password set on the new site is not overwritten; their orders still link up
  through the username;
- if every product of the dump is already here, nothing is loaded;
- if a product id of the dump is taken here by a different product, nothing
  is loaded and the clash is reported (no silent overwrite).
"""

import json
from io import StringIO
from pathlib import Path

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from shop.models import Order, Product


class Command(BaseCommand):
    help = "Load the Render dumpdata file into this database (one-time move)."

    def add_arguments(self, parser):
        parser.add_argument("dump", help="Path to the dumpdata JSON file")

    def handle(self, *args, dump, **options):
        objects = json.loads(Path(dump).read_text(encoding="utf-8"))
        products = {o["pk"]: o["fields"].get("title", "") for o in objects if o["model"] == "shop.product"}
        self.stdout.write(
            f"[restore] Dump: {len(objects)} objects, {len(products)} products, "
            f"{sum(o['model'] == 'shop.order' for o in objects)} orders, "
            f"{sum(o['model'] == 'auth.user' for o in objects)} users"
        )
        if not products:
            raise CommandError("[restore] The dump has no products: refusing to continue")

        here = dict(Product.objects.filter(pk__in=products).values_list("pk", "title"))
        if len(here) == len(products) and all(here[pk] == name for pk, name in products.items()):
            self.stdout.write("[restore] All products are already here: nothing to do")
            return

        clashes = [(pk, here[pk], products[pk]) for pk in here if here[pk] != products[pk]]
        if clashes:
            for pk, new, old in clashes:
                self.stdout.write(f"[restore] id {pk}: here '{new}', in Render '{old}'")
            raise CommandError(
                f"[restore] {len(clashes)} product id(s) are taken by other products: not loading"
            )

        User = get_user_model()
        existing = set(User.objects.values_list("username", flat=True))
        kept = [
            o for o in objects
            if not (o["model"] == "auth.user" and o["fields"].get("username") in existing)
        ]
        skipped = len(objects) - len(kept)
        if skipped:
            self.stdout.write(f"[restore] Keeping {skipped} existing account(s) as they are")

        filtered = Path(dump).with_suffix(".filtered.json")
        filtered.write_text(json.dumps(kept), encoding="utf-8")

        with transaction.atomic():
            call_command("loaddata", str(filtered), stdout=self.stdout)

            # Primary-key sequences must continue after the copied rows.
            if connection.vendor == "postgresql":
                out = StringIO()
                for app in ("auth", "shop"):
                    call_command("sqlsequencereset", app, stdout=out)
                if out.getvalue().strip():
                    with connection.cursor() as cursor:
                        cursor.execute(out.getvalue())

        self.stdout.write(
            self.style.SUCCESS(
                f"[restore] Done: products={Product.objects.count()} "
                f"orders={Order.objects.count()} users={User.objects.count()}"
            )
        )
