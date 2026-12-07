#!/usr/bin/env python3
"""Download the official Waters/Supremica release and unpack it for the harness.

Result: waters/Supremica.jar (the folder the CLI searches).
Only the Python standard library is used.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

REPO = "Chalmers-Control-Automation-Mechatronics/Supremica"
API = f"https://api.github.com/repos/{REPO}/releases"
ROOT = Path(__file__).resolve().parent.parent
MARKER = ".release"
ASSET_RE = re.compile(r'''https://github\.com/[^\s)\]"<>]+/(waterside[^\s/)\]"<>]*\.(?:zip|tar\.gz))''')


def fetch(url: str, accept: str | None = None) -> bytes:
    headers = {"User-Agent": "supremica-agent-harness-configure"}
    if accept:
        headers["Accept"] = accept
    token = os.environ.get("GITHUB_TOKEN")
    if token and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {token}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=120) as resp:
        return resp.read()


def java_bits(java: str) -> str | None:
    """Return 'amd64' or 'x86' according to the JVM the harness will use."""
    try:
        out = subprocess.run([java, "-XshowSettings:properties", "-version"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    match = re.search(r"sun\.arch\.data\.model = (\d+)", out.stdout + out.stderr)
    if not match:
        return None
    return "amd64" if match.group(1) == "64" else "x86"


def platform_key(arch: str | None) -> tuple[str, str, str]:
    """Return (dir name, asset marker, arch) for this machine."""
    if sys.platform.startswith("win"):
        system, marker = "windows", "win32"
    elif sys.platform.startswith("linux"):
        system, marker = "linux", "linux"
    else:
        sys.exit(f"Sistema não suportado pelo release oficial: {sys.platform}")
    if not arch:
        java = shutil.which(os.environ.get("SUPREMICA_JAVA") or "java")
        arch = java_bits(java) if java else None
        if not arch:
            print("aviso: Java não encontrado; assumindo 64 bits.", file=sys.stderr)
            arch = "amd64"
    return system, marker, arch


def releases_from_atom() -> list[dict]:
    """Fallback without API quota: the public releases feed carries the release notes."""
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(fetch(f"https://github.com/{REPO}/releases.atom"))
    out = []
    for entry in root.findall("a:entry", ns):
        tag = entry.findtext("a:id", "", ns).rsplit("/", 1)[-1]
        body = html.unescape(entry.findtext("a:content", "", ns))
        out.append({"tag_name": tag, "body": body, "assets": [], "prerelease": False})
    return out


def find_release(tag: str | None) -> dict:
    try:
        releases = json.loads(fetch(API, "application/vnd.github+json"))
    except (urllib.error.URLError, OSError) as exc:
        print(f"aviso: API do GitHub indisponível ({exc}); usando o feed de releases.", file=sys.stderr)
        releases = releases_from_atom()
    releases = [r for r in releases if not r.get("draft")]
    if tag:
        releases = [r for r in releases if r["tag_name"] == tag]
    stable = [r for r in releases if not r.get("prerelease")] or releases
    if not stable:
        sys.exit("Nenhum release encontrado.")
    return stable[0]


def asset_url(release: dict, marker: str, arch: str) -> str:
    urls = [u for u in ASSET_RE.finditer(release.get("body") or "")]
    urls += [type("M", (), {"group": lambda s, i, a=a: a["browser_download_url"] if i == 0 else a["name"]})()
             for a in release.get("assets", [])]
    for m in urls:
        name = m.group(1)
        if marker in name and arch in name:
            return m.group(0)
    sys.exit(f"Release {release['tag_name']} não tem arquivo para {marker}/{arch}.")


def extract(archive: Path, dest: Path) -> None:
    dest.mkdir(parents=True)
    root = dest.resolve()
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as zf:
            for member in zf.namelist():
                if not (root / member).resolve().is_relative_to(root):
                    sys.exit(f"Entrada insegura no arquivo: {member}")
            zf.extractall(dest)
    else:
        with tarfile.open(archive) as tf:
            tf.extractall(dest, filter="data") if sys.version_info >= (3, 12) else tf.extractall(dest)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tag", help="release específico, ex.: RELEASE_2.8 (padrão: último)")
    ap.add_argument("--arch", choices=("amd64", "x86"), help="bits da JVM (padrão: detectado)")
    ap.add_argument("--force", action="store_true", help="baixa e extrai novamente")
    args = ap.parse_args()

    _, marker, arch = platform_key(args.arch)
    target = ROOT / "waters"
    release = find_release(args.tag)
    tag = release["tag_name"]
    stamp = f"{tag} {marker} {arch}"
    marker_file = target / MARKER

    if (target / "Supremica.jar").is_file() and not args.force:
        if marker_file.is_file() and marker_file.read_text().strip() == stamp:
            print(f"Já configurado: {target} ({stamp}). Use --force para refazer.")
            return 0

    url = asset_url(release, marker, arch)
    print(f"Release {tag}: baixando {url}")
    with tempfile.TemporaryDirectory(prefix="supremica-") as tmp:
        archive = Path(tmp) / url.rsplit("/", 1)[1]
        archive.write_bytes(fetch(url))
        unpacked = Path(tmp) / "out"
        extract(archive, unpacked)
        src = next((p.parent for p in unpacked.rglob("Supremica.jar")), None)
        if src is None:
            sys.exit("Supremica.jar não encontrado no arquivo baixado.")
        if target.exists():
            shutil.rmtree(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(target))
    for exe in ("waters", "wcheck"):  # tar/zip keep modes on Linux; make sure anyway
        path = target / exe
        if path.is_file():
            path.chmod(path.stat().st_mode | 0o111)
    marker_file.write_text(stamp + "\n")
    print(f"Pronto: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
