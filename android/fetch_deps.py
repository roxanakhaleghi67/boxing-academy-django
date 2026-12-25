#!/usr/bin/env python3
"""گرفتن کتابخانه‌های جاوا/اندروید از آینه‌های ماون، بدون Gradle.

سرور به Google Maven دسترسی ندارد؛ پس آینه‌های تنسنت/هواوی (که Google Maven را
آینه می‌کنند) و Maven Central استفاده می‌شوند. برای هر مختصات، POM خوانده می‌شود،
وابستگی‌های compile به‌صورت بازگشتی گرفته می‌شوند و برای AAR فایل classes.jar
بیرون کشیده می‌شود. خروجی: پوشهٔ libs با فایل‌های jar و فهرست آن‌ها.
"""
import io
import os
import re
import sys
import urllib.request
import zipfile

MIRRORS = [
    "https://mirrors.cloud.tencent.com/nexus/repository/maven-public/",
    "https://mirrors.huaweicloud.com/repository/maven/",
    "https://repo1.maven.org/maven2/",
]

ROOTS = sys.argv[1:] or ["androidx.health.connect:connect-client:1.1.0-alpha07"]
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "libs")

SKIP_GROUPS = (
    "junit",
    "org.jetbrains.kotlin:kotlin-test",
    # guava خودش ListenableFuture را دارد؛ این نسخهٔ جدا کلاس تکراری می‌سازد
    "com.google.guava:listenablefuture",
)
SKIP_SCOPES = {"provided", "test", "system"}


def fetch(path: str):
    for m in MIRRORS:
        url = m + path
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return r.read()
        except Exception:
            continue
    return None


def coord_path(group, artifact, version, ext):
    return f"{group.replace('.', '/')}/{artifact}/{version}/{artifact}-{version}.{ext}"


def pom_deps(xml: bytes):
    """وابستگی‌های compile را از POM بیرون می‌کشد."""
    text = xml.decode("utf-8", "replace")
    text = re.sub(r"<dependencyManagement>.*?</dependencyManagement>", "", text, flags=re.S)
    deps = []
    for block in re.findall(r"<dependency>(.*?)</dependency>", text, flags=re.S):
        def tag(name):
            m = re.search(rf"<{name}>(.*?)</{name}>", block, flags=re.S)
            return m.group(1).strip() if m else ""
        scope = tag("scope") or "compile"
        if tag("optional") == "true" or scope in SKIP_SCOPES:
            continue
        g, a, v = tag("groupId"), tag("artifactId"), tag("version")
        if not (g and a and v) or v.startswith("$"):
            continue
        if any(g.startswith(s.split(":")[0]) and (":" not in s or s.split(":")[1] == a) for s in SKIP_GROUPS):
            continue
        deps.append((g, a, v))
    return deps


def main():
    os.makedirs(OUT, exist_ok=True)
    seen, queue, jars, skipped = set(), list(ROOTS), [], []
    while queue:
        coord = queue.pop(0)
        try:
            g, a, v = coord.split(":")
        except ValueError:
            continue
        if (g, a) in seen:
            continue
        seen.add((g, a))
        pom = fetch(coord_path(g, a, v, "pom"))
        if pom is None:
            skipped.append(coord)
            continue
        for d in pom_deps(pom):
            queue.append(":".join(d))
        packaging = "jar"
        m = re.search(r"<packaging>(.*?)</packaging>", pom.decode("utf-8", "replace"))
        if m:
            packaging = m.group(1).strip()
        target = os.path.join(OUT, f"{a}-{v}.jar")
        if packaging == "aar":
            blob = fetch(coord_path(g, a, v, "aar"))
            if blob is None:
                skipped.append(coord + " (aar)")
                continue
            aar = zipfile.ZipFile(io.BytesIO(blob))
            if "classes.jar" in aar.namelist():
                with open(target, "wb") as fh:
                    fh.write(aar.read("classes.jar"))
                jars.append(target)
            # منابع AAR (اگر داشت) برای aapt2 نگه داشته می‌شود
            res_names = [n for n in aar.namelist() if n.startswith("res/") and not n.endswith("/")]
            if res_names:
                resdir = os.path.join(OUT, "res", f"{a}-{v}")
                for n in res_names:
                    dest = os.path.join(resdir, n)
                    os.makedirs(os.path.dirname(dest), exist_ok=True)
                    with open(dest, "wb") as fh:
                        fh.write(aar.read(n))
            if "AndroidManifest.xml" in aar.namelist():
                with open(os.path.join(OUT, f"{a}-{v}.manifest.xml"), "wb") as fh:
                    fh.write(aar.read("AndroidManifest.xml"))
        else:
            blob = fetch(coord_path(g, a, v, "jar"))
            if blob is None:
                skipped.append(coord + " (jar)")
                continue
            with open(target, "wb") as fh:
                fh.write(blob)
            jars.append(target)
    with open(os.path.join(OUT, "jars.txt"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(jars))
    print(f"jars: {len(jars)} | artifacts: {len(seen)}")
    if skipped:
        print("skipped:", ", ".join(skipped[:12]))
    for j in jars:
        print("  ", os.path.basename(j), os.path.getsize(j) // 1024, "KB")


if __name__ == "__main__":
    main()
