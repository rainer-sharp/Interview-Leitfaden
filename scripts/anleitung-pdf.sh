#!/bin/sh
# Erzeugt docs/Bedienungsanleitung.pdf aus docs/BEDIENUNGSANLEITUNG.md – nach jeder Änderung der Anleitung ausführen.
#   Deckblatt mit Datum und Version (git describe), anklickbares Inhaltsverzeichnis, Fußzeile mit Seitenzahlen.
#   Gestaltung: docs/anleitung-pdf.css
# Voraussetzungen: pandoc und ein Python mit WeasyPrint (die Projekt-Umgebung .venv aus `make setup` hat es).
# Aufruf im Repo-Verzeichnis:
#   scripts/anleitung-pdf.sh              Python aus .venv
#   PY=/pfad/zu/python scripts/anleitung-pdf.sh
#   VERSION=v1.1.0 scripts/anleitung-pdf.sh   vor einem Release: Version des kommenden Tags aufs Deckblatt
set -eu
cd "$(dirname "$0")/.."

PY="${PY:-.venv/bin/python}"
fail() { printf 'FEHLER: %s\n' "$*" >&2; exit 1; }
command -v pandoc >/dev/null || fail "pandoc ist nicht installiert (z. B. sudo apt install pandoc)."
"$PY" -c "import weasyprint" 2>/dev/null \
  || fail "Python mit WeasyPrint nicht gefunden ($PY). 'make setup' ausführen oder PY=… setzen."

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# Die erste Zeile (Titel) entfällt, sie steht auf dem Deckblatt.
tail -n +2 docs/BEDIENUNGSANLEITUNG.md | pandoc -f gfm -t html5 -o "$work/body.html"
version="${VERSION:-$(git describe --tags --always 2>/dev/null || echo "unbekannt")}"

"$PY" - "$work/body.html" "$version" docs/anleitung-pdf.css docs/Bedienungsanleitung.pdf <<'PYEOF'
import html
import re
import sys
from datetime import date
from pathlib import Path

from weasyprint import HTML

body_file, raw_version, css_file, target = sys.argv[1:]
body = Path(body_file).read_text(encoding="utf-8")
# Links auf andere Markdown-Dateien gingen im PDF ins Leere: als Dateiangabe ausschreiben.
body = re.sub(r'<a\s+href="([A-Z_]+\.md)">(.*?)</a>', r"\2 (docs/\1)", body, flags=re.S)

# Version wie in der App: v1.0.0 → 1.0.0, v1.0.0-3-gabc1234 → 1.0.0+3 (abc1234)
match = re.fullmatch(r"v?(\d+\.\d+\.\d+(?:[-.][0-9A-Za-z.]+?)?)(?:-(\d+)-g([0-9a-f]+))?", raw_version)
version = (f"{match[1]}+{match[2]} ({match[3]})" if match[2] else match[1]) if match else raw_version

cover = f"""<section class="cover">
<div class="brand">Interview-Leitfaden</div>
<h1>Bedienungsanleitung</h1>
<div class="sub">Interviews vorbereiten, führen, transkribieren und mit KI auswerten</div>
<div class="meta">Stand: {date.today():%d.%m.%Y} · Version {html.escape(version)}<br>
Installation und Betrieb: siehe Installationsanleitung (docs/INSTALLATION.md)<br>
https://github.com/rainer-sharp/Interview-Leitfaden</div>
</section>"""
document = (
    '<!doctype html><html lang="de"><head><meta charset="utf-8">'
    "<title>Interview-Leitfaden – Bedienungsanleitung</title></head>"
    f"<body>{cover}{body}</body></html>"
)
HTML(string=document).write_pdf(target, stylesheets=[css_file])
PYEOF
echo "Erzeugt: docs/Bedienungsanleitung.pdf (Version $version)"
