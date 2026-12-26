"""Merge the open anatomy pieces into one GLB per body layer."""
from django.core.management.base import BaseCommand

from twin import anatomy


class Command(BaseCommand):
    help = "لایه‌های آناتومی واقعی (Z-Anatomy، پروانهٔ CC BY-SA 4.0) را می‌سازد و کش می‌کند."

    def add_arguments(self, parser):
        parser.add_argument("--layer", default="", help="bones | muscle | organs | vessels (خالی = همه)")
        parser.add_argument("--force", action="store_true", help="کش را نادیده بگیر و از نو بساز")

    def handle(self, *args, **opts):
        layer = (opts["layer"] or "").strip()
        force = opts["force"]
        if layer:
            path, meta = anatomy.build(layer, force=force)
            self.stdout.write(f"{layer}: {path} {meta}")
            return
        for name, meta in anatomy.build_all(force=force).items():
            if "error" in meta:
                self.stdout.write(f"{name}: ERROR {meta['error']}")
            else:
                self.stdout.write(
                    f"{name}: {meta['pieces']} pieces, {meta['vertices']} verts, "
                    f"{meta['size_mb']} MB, height {meta['height_m']} m"
                )
