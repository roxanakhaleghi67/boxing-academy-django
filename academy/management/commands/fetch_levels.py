"""سه ستون آماتور / نخبه / رکورد المپیک جدول رکورد را از ادبیات علمی پر می‌کند.

برای هر پارامتر سه جست‌وجوی جداگانه در Europe PMC زده می‌شود (آماتور، نخبه،
المپیک). هر عدد فقط وقتی ثبت می‌شود که در چکیده با واحد درست کنار کلیدواژه
آمده باشد؛ حداقل دو عدد لازم است و میانه گرفته می‌شود. منبع در levels_note
ذخیره می‌شود. عدد ساختگی نوشته نمی‌شود. جست‌وجوها موازی اجرا می‌شوند.
"""
from concurrent.futures import ThreadPoolExecutor

from django.core.management.base import BaseCommand

from academy.models import Benchmark
from academy.records import (LEVEL_FIELDS, LEVEL_QUERIES, SPECS, _cite, _numbers,
                             _search)

FA_LEVEL = {"amateur": "آماتور", "elite": "نخبه", "olympic": "المپیک"}


def _one_level(spec, level, page_size):
    query = LEVEL_QUERIES[level].format(kw=spec["keywords"][0])
    try:
        data = _search(query, page_size=page_size)
    except Exception as exc:  # noqa: BLE001
        return spec["key"], level, None, None, 0, str(exc)
    numbers, cite = [], None
    for result in (data.get("resultList") or {}).get("result", []):
        found = _numbers(result.get("abstractText") or "", spec)
        numbers.extend(found)
        if found and cite is None:
            cite = _cite(result)
    if not numbers:
        return spec["key"], level, None, cite, 0, ""
    numbers.sort()
    return spec["key"], level, round(numbers[len(numbers) // 2], 2), cite, len(numbers), ""


class Command(BaseCommand):
    help = "ستون‌های آماتور، نخبه و رکورد المپیک را با منابع علمی پر می‌کند."

    def add_arguments(self, parser):
        parser.add_argument("--key", default="")
        parser.add_argument("--page-size", type=int, default=10)
        parser.add_argument("--workers", type=int, default=4)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **options):
        specs = [s for s in SPECS if not options["key"] or s["key"] == options["key"]]
        tasks = [(spec, level) for spec in specs for level in LEVEL_QUERIES]
        results = {}
        with ThreadPoolExecutor(max_workers=max(1, options["workers"])) as pool:
            futures = [pool.submit(_one_level, spec, level, options["page_size"])
                       for spec, level in tasks]
            for fut in futures:
                key, level, median, cite, count, error = fut.result()
                if error:
                    self.stderr.write(f"[{key}/{level}] {error}")
                if median is not None:
                    results.setdefault(key, {})[level] = (median, cite, count)

        filled = 0
        for spec in specs:
            rows = results.get(spec["key"])
            bench = Benchmark.objects.filter(title=spec["title"]).first()
            if not rows or not bench:
                self.stdout.write(f"[{spec['key']}] داده کافی نبود")
                continue
            notes = []
            if options["dry_run"]:
                self.stdout.write(f"[{spec['key']}] {rows}")
                continue
            fields = []
            for level, (median, cite, count) in rows.items():
                setattr(bench, LEVEL_FIELDS[level], median)
                fields.append(LEVEL_FIELDS[level])
                journal = (cite or {}).get("note") or "Europe PMC"
                notes.append(f"{FA_LEVEL[level]}: میانهٔ {median} از {count} عدد ({journal})")
            bench.levels_note = " · ".join(notes)[:300]
            bench.save(update_fields=fields + ["levels_note"])
            filled += 1
            self.stdout.write(f"[{spec['key']}] {bench.levels_note[:110]}")

        self.stdout.write(self.style.SUCCESS(f"ستون‌های سطح: {filled} ردیف پر شد"))
