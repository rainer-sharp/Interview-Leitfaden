"""KI-Entwurf eines Fragenkatalogs für eine Gruppe.

Die App baut aus Projekt- und Gruppenbeschreibung einen Prompt, der auch das Importformat (JSON) beschreibt. Die
Antwort des Modells läuft durch denselben Parser wie ein Datei-Import und wird als neuer Katalog gespeichert; gibt
es den Namen in der Gruppe schon, als dessen nächste Version. Es gilt der LLM-Server aus den Einstellungen.
"""
import logging
import re
from dataclasses import replace

from sqlalchemy.orm import Session, sessionmaker

from app.db import get_engine
from app.importers.parser import ParseResult, parse_json
from app.models import CatalogGeneration, Group, now
from app.services import audit
from app.services import catalog as catalog_service
from app.services import evaluation as llm
from app.services import settings as settings_service

logger = logging.getLogger(__name__)

BUSY = ("wartend", "laeuft")
MIN_QUESTIONS, MAX_QUESTIONS, DEFAULT_QUESTIONS = 1, 100, 15
DEFAULT_NAME = "KI-Entwurf"
ALLOWED_TYPES = ("text", "skala", "ja_nein")

INSTRUCTIONS = """Du bist erfahren in qualitativer Forschung und entwirfst Leitfäden für Interviews. Du schreibst \
klare, neutrale, nicht suggestive Fragen auf Deutsch in der Sie-Form, je Eintrag genau eine Frage. Du hältst dich an \
das vorgegebene Ausgabeformat und antwortest ausschließlich mit dem JSON-Objekt, ohne Erklärungen davor oder \
danach."""

IMPORT_FORMAT = """## Ausgabeformat (Importformat)

Antworte ausschließlich mit einem JSON-Objekt in genau dieser Form, ohne Markdown-Codeblock und ohne weiteren Text:

{"fragen": [
  {"abschnitt": "Einstieg", "frage": "Wie sieht Ihr typischer Arbeitstag aus?", "hinweis": "Locker beginnen, \
Vertrauen aufbauen", "pflicht": true, "typ": "text"},
  {"abschnitt": "Zufriedenheit", "frage": "Wie zufrieden sind Sie insgesamt mit den Lieferzeiten?", "hinweis": "Skala \
1 (gar nicht) bis 5 (sehr), danach nach Gründen fragen", "pflicht": false, "typ": "skala"}
]}

Felder je Frage:
- "abschnitt": kurzer Name des Themenblocks (2–4 Wörter). Fragen desselben Abschnitts stehen direkt hintereinander.
- "frage": die Frage so, wie der Interviewer sie stellt. Pflichtfeld, nie leer.
- "hinweis": kurze Hilfe für den Interviewer, z. B. mögliche Nachfragen oder worauf zu achten ist; darf "" sein.
- "pflicht": true für Kernfragen, die in jedem Interview gestellt werden müssen, sonst false.
- "typ": genau einer der Werte "text" (offene Antwort), "skala" (Bewertung auf einer Skala) oder "ja_nein".

Die Reihenfolge der Liste ist die Reihenfolge im Interview."""


# ------------------------------------------------------------------ Prompt
def _section(title: str, text: str) -> list[str]:
    return [f"## {title}", "", text.strip() or "(keine Beschreibung hinterlegt)", ""]


def build_prompt(group: Group, anzahl: int) -> str:
    project = group.project
    lines = [
        "# Auftrag",
        "",
        f"Erstelle einen Interview-Leitfaden mit genau {anzahl} Fragen für die Personengruppe „{group.name}“ im "
        f"Projekt „{project.name}“. Richte Inhalt, Schwerpunkte und Sprache nach den folgenden Beschreibungen aus.",
        "",
        *_section(f"Projekt: {project.name}", project.beschreibung),
        *_section(f"Personengruppe: {group.name}", group.beschreibung),
        "## Anforderungen",
        "",
        f"- Genau {anzahl} Fragen, gegliedert in sinnvolle Abschnitte: mit einem lockeren Einstieg beginnen und mit "
        "einer offenen Abschlussfrage enden (z. B. ob noch etwas Wichtiges fehlt).",
        "- Überwiegend offene Fragen (typ \"text\"); \"skala\" und \"ja_nein\" nur, wo eine Einstufung wirklich "
        "hilft.",
        "- Fragen, die die Ziele des Projekts direkt betreffen, als Pflichtfragen markieren.",
        "- Keine Fragen, die Personen- oder Firmendaten abfragen, die ohnehin bekannt sind (Name, Organisation, "
        "Datum).",
        "",
        IMPORT_FORMAT,
    ]
    return "\n".join(lines) + "\n"


# ------------------------------------------------------------------ Antwort
_FENCE = re.compile(r"```(?:json)?\s*\n(.*?)\n```", re.S)


def extract_json(text: str) -> str:
    """Das JSON aus der Antwort: ohne Reasoning, Codeblock und Text davor oder danach."""
    text = llm.clean_answer(text)
    fenced = _FENCE.search(text)
    if fenced:
        text = fenced.group(1)
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        return text.strip()
    start = min(starts)
    end = text.rfind("}" if text[start] == "{" else "]")
    return text[start : end + 1] if end > start else text[start:]


def parse_answer(text: str, anzahl: int) -> tuple[ParseResult, list[str]]:
    """Prüft die Antwort wie einen JSON-Import. Liefert das Ergebnis und Hinweise zu Korrekturen."""
    result = parse_json(extract_json(text).encode())
    notes = [f"Zeile {w.zeile}: {w.meldung}" if w.zeile else w.meldung for w in result.warnings]
    if result.errors:
        return result, notes
    changed = sum(row.typ not in ALLOWED_TYPES for row in result.rows)
    for row in result.rows:
        if row.typ not in ALLOWED_TYPES:
            row.typ = "text"
    if changed:
        notes.append(f"{changed} Frage(n) mit nicht vorgesehenem Typ als „text“ übernommen.")
    if len(result.rows) > anzahl:
        notes.append(
            f"Das Modell lieferte {len(result.rows)} statt {anzahl} Fragen; übernommen wurden die ersten {anzahl}."
        )
        result.rows = result.rows[:anzahl]
    elif len(result.rows) < anzahl:
        notes.append(f"Das Modell lieferte nur {len(result.rows)} statt {anzahl} Fragen.")
    return result, notes


def _parse_error(result: ParseResult) -> str:
    details = "; ".join(f"Zeile {e.zeile}: {e.meldung}" if e.zeile else e.meldung for e in result.errors[:3])
    if not details:
        details = "keine Fragen gefunden"
    return f"Die Antwort des Modells ließ sich nicht als Fragenliste importieren ({details}). Bitte erneut versuchen."


# ------------------------------------------------------------------ Aufträge
def _sessions() -> sessionmaker:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def start(db: Session, group: Group, anzahl: int, name: str, prompt: str) -> CatalogGeneration:
    """Reiht den Entwurf ein (ersetzt den vorigen Auftrag der Gruppe). Der Aufrufer committet und weckt den Worker."""
    job = group.generation
    if job is None:
        job = CatalogGeneration(group=group, fehler="", hinweise="", modell="", fragen=0)
        db.add(job)
    job.status, job.anzahl, job.name, job.prompt = "wartend", anzahl, name, prompt
    job.fehler, job.hinweise, job.modell, job.fragen = "", "", "", 0
    job.questionnaire_id, job.gestartet_am, job.fertig_am = None, None, None
    return job


def process_next(generator: llm.Generator = llm.generate) -> bool:
    """Erstellt den ältesten wartenden Entwurf. False, wenn keiner wartet."""
    with _sessions()() as db:
        waiting = db.query(CatalogGeneration).filter(CatalogGeneration.status == "wartend")
        job = waiting.order_by(CatalogGeneration.id).first()
        if job is None:
            return False
        job.status, job.gestartet_am = "laeuft", now()
        db.commit()
        job_id, prompt, anzahl = job.id, job.prompt, job.anzahl
        server = replace(settings_service.llm(db), anweisung=INSTRUCTIONS)

    text, error, model = "", "", server.model
    try:
        model = llm.resolve_model(server)
        text = generator(server, model, prompt)
    except llm.EvaluationError as exc:
        error = str(exc)
    except Exception as exc:  # noqa: BLE001 – jeder Fehler soll beim Auftrag sichtbar werden
        logger.exception("KI-Katalog %s fehlgeschlagen", job_id)
        error = f"Unerwarteter Fehler: {type(exc).__name__}: {exc}"

    with _sessions()() as db:
        job = db.get(CatalogGeneration, job_id)
        if job is None or job.status != "laeuft":  # inzwischen verworfen
            return True
        job.modell = model
        if not error:
            result, notes = parse_answer(text, anzahl)
            if result.ok:
                catalog = catalog_service.new_catalog_or_version(db, job.group, job.name)
                catalog_service.add_rows(catalog, result.rows)
                db.flush()
                job.questionnaire_id, job.fragen, job.hinweise = catalog.id, len(result.rows), "\n".join(notes)
                audit.log(db, "questionnaire", catalog.id, "ki_entwurf")
            else:
                error = _parse_error(result)
        if error:
            job.status, job.fehler = "fehler", error
        else:
            job.status, job.fertig_am = "fertig", now()
        audit.log(db, "ki-katalog", job.group_id, "ki-katalog-fehler" if error else "ki-katalog-erstellt")
        db.commit()
    return True


def requeue_interrupted() -> int:
    with _sessions()() as db:
        rows = db.query(CatalogGeneration).filter(CatalogGeneration.status == "laeuft").all()
        for job in rows:
            job.status = "wartend"
        db.commit()
        return len(rows)
