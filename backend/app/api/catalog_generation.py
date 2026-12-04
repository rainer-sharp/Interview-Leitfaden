"""Fragenkatalog für eine Gruppe mit KI erstellen: Prompt ansehen, Auftrag starten, Stand abfragen, verwerfen.

Wer Kataloge der Gruppe pflegen darf (sie sehen kann), darf auch einen Entwurf erstellen lassen. Der Entwurf wird
als eigener Katalog bzw. neue Version importiert; bestehende Kataloge bleiben unverändert.
"""
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.api import access
from app.api.access import Me
from app.api.deps import Db
from app.api.schemas import CatalogGenerationIn, CatalogGenerationOut
from app.models import Group, Questionnaire
from app.services import audit
from app.services import catalog_generation as service
from app.services import evaluation as evaluation_service

router = APIRouter(prefix="/groups/{group_id}/ki-katalog")

Count = Annotated[int, Query(ge=service.MIN_QUESTIONS, le=service.MAX_QUESTIONS)]


def _out(db: Db, group: Group) -> dict:
    data = {
        "projekt_beschreibung": bool(group.project.beschreibung.strip()),
        "gruppe_beschreibung": bool(group.beschreibung.strip()),
    }
    job = group.generation
    if job is None:
        return {**data, "status": "keine"}
    fields = (
        "status", "anzahl", "name", "prompt", "fehler", "hinweise", "modell", "fragen", "gestartet_am", "fertig_am",
    )
    data |= {field: getattr(job, field) for field in fields}
    # Der Katalog kann inzwischen gelöscht sein
    catalog = db.get(Questionnaire, job.questionnaire_id) if job.questionnaire_id else None
    if catalog is not None:
        data |= {"questionnaire_id": catalog.id, "katalog_version": catalog.version}
    return data


@router.get("", response_model=CatalogGenerationOut)
def get_generation(group_id: int, db: Db, me: Me):
    return _out(db, access.group(db, me, group_id))


@router.get("/prompt")
def get_prompt(group_id: int, db: Db, me: Me, anzahl: Count = service.DEFAULT_QUESTIONS) -> dict:
    """Der Prompt, den die App aus Projekt- und Gruppenbeschreibung erstellen würde."""
    return {"prompt": service.build_prompt(access.group(db, me, group_id), anzahl)}


@router.post("", response_model=CatalogGenerationOut, status_code=202)
def start_generation(group_id: int, body: CatalogGenerationIn, db: Db, me: Me):
    group = access.group(db, me, group_id)
    if group.generation is not None and group.generation.status in service.BUSY:
        raise HTTPException(status_code=409, detail="Für diese Gruppe wird gerade schon ein Katalog erstellt.")
    prompt = body.prompt.strip() or service.build_prompt(group, body.anzahl)
    service.start(db, group, body.anzahl, body.name, prompt)
    audit.log(db, "ki-katalog", group.id, "ki-katalog-gestartet")
    db.commit()
    evaluation_service.worker.notify()
    return _out(db, group)


@router.delete("", status_code=204)
def delete_generation(group_id: int, db: Db, me: Me) -> None:
    """Verwirft den Auftrag bzw. seine Anzeige. Ein bereits angelegter Katalog bleibt bestehen."""
    group = access.group(db, me, group_id)
    if group.generation is not None:
        db.delete(group.generation)
        audit.log(db, "ki-katalog", group.id, "ki-katalog-verworfen")
        db.commit()
