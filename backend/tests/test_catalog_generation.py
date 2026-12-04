"""Fragenkatalog je Gruppe mit KI erstellen: Prompt, Auftrag, Import der Antwort als Katalog bzw. neue Version."""
import json

import pytest

from app.services import catalog_generation as service
from app.services import evaluation

QUESTIONS = [
    {"abschnitt": "Einstieg", "frage": "Wie sieht Ihr Arbeitstag aus?", "hinweis": "Locker", "pflicht": True, "typ": "text"},
    {"abschnitt": "Lager", "frage": "Wie zufrieden sind Sie mit dem Lager?", "hinweis": "", "pflicht": False, "typ": "skala"},
    {"abschnitt": "Lager", "frage": "Nutzen Sie Scanner?", "hinweis": "", "pflicht": False, "typ": "auswahl"},
    {"abschnitt": "Abschluss", "frage": "Fehlt noch etwas?", "hinweis": "", "pflicht": False, "typ": "text"},
]
ANSWER = "<think>Ich plane erst.</think>Hier der Leitfaden:\n```json\n" + json.dumps({"fragen": QUESTIONS}) + "\n```"


@pytest.fixture
def group(client):
    project = client.post(
        "/api/projekte", json={"name": "Lieferanten", "beschreibung": "Lieferketten verbessern\n- Ziel: schneller"}
    ).json()
    return client.post(
        "/api/groups",
        json={"name": "Lagerpersonal", "beschreibung": "Mitarbeitende im Wareneingang", "projekt_id": project["id"]},
    ).json()


@pytest.fixture(autouse=True)
def auto_model(monkeypatch):
    monkeypatch.setattr(evaluation, "list_models", lambda server, timeout=10: ["modell-a"])


def url(group, suffix=""):
    return f"/api/groups/{group['id']}/ki-katalog{suffix}"


def run(answer=ANSWER, calls=None):
    def generator(server, model, prompt):
        if calls is not None:
            calls.append({"anweisung": server.anweisung, "model": model, "prompt": prompt})
        return answer

    return service.process_next(generator)


def test_prompt_contains_descriptions_and_import_format(client, group):
    prompt = client.get(url(group, "/prompt"), params={"anzahl": 12}).json()["prompt"]
    assert "genau 12 Fragen" in prompt and "„Lagerpersonal“" in prompt
    assert "Lieferketten verbessern\n- Ziel: schneller" in prompt and "Mitarbeitende im Wareneingang" in prompt
    assert '{"fragen": [' in prompt and '"ja_nein"' in prompt and "auswahl" not in prompt
    assert client.get(url(group, "/prompt"), params={"anzahl": 0}).status_code == 422
    assert client.get(url(group, "/prompt"), params={"anzahl": 101}).status_code == 422


def test_without_descriptions_says_so(client):
    bare = client.post("/api/groups", json={"name": "Ohne"}).json()
    state = client.get(url(bare)).json()
    assert state["status"] == "keine" and state["gruppe_beschreibung"] is False
    assert "(keine Beschreibung hinterlegt)" in client.get(url(bare, "/prompt")).json()["prompt"]


def test_generation_imports_catalog_and_then_new_version(client, group):
    calls = []
    started = client.post(url(group), json={"anzahl": 3, "name": "KI-Entwurf"})
    assert started.status_code == 202 and started.json()["status"] == "wartend"
    assert "genau 3 Fragen" in started.json()["prompt"]
    assert client.post(url(group), json={"anzahl": 3, "name": "X"}).status_code == 409
    assert run(calls=calls) is True and run() is False
    assert calls[0]["anweisung"] == service.INSTRUCTIONS and calls[0]["model"] == "modell-a"

    state = client.get(url(group)).json()
    assert state["status"] == "fertig" and state["fragen"] == 3 and state["katalog_version"] == 1
    assert "4 statt 3" in state["hinweise"] and "als „text“" in state["hinweise"]
    catalog = client.get(f"/api/questionnaires/{state['questionnaire_id']}").json()
    assert catalog["name"] == "KI-Entwurf" and catalog["projekt_id"] == group["projekt_id"]
    assert [(q["position"], q["abschnitt"], q["typ"]) for q in catalog["questions"]] == [
        (1, "Einstieg", "text"), (2, "Lager", "skala"), (3, "Lager", "text")
    ]
    assert catalog["questions"][0]["pflicht"] is True and catalog["questions"][0]["hinweis"] == "Locker"

    # Gleicher Name: neue Version, die erste bleibt unverändert
    client.post(url(group), json={"anzahl": 4, "name": "KI-Entwurf"})
    run()
    second = client.get(url(group)).json()
    assert second["katalog_version"] == 2 and second["fragen"] == 4 and second["hinweise"].count("\n") == 0
    versions = [c["version"] for c in client.get(f"/api/groups/{group['id']}").json()["questionnaires"]]
    assert versions == [1, 2]


def test_own_prompt_is_sent_unchanged(client, group):
    calls = []
    client.post(url(group), json={"anzahl": 2, "name": "Eigen", "prompt": "  Mein eigener Prompt  "})
    run(calls=calls)
    assert calls[0]["prompt"] == "Mein eigener Prompt"
    assert client.get(url(group)).json()["prompt"] == "Mein eigener Prompt"


def test_unusable_answer_is_an_error_without_catalog(client, group):
    client.post(url(group), json={"anzahl": 5, "name": "KI-Entwurf"})
    run(answer="Dazu kann ich leider nichts sagen.")
    state = client.get(url(group)).json()
    assert state["status"] == "fehler" and "ließ sich nicht als Fragenliste importieren" in state["fehler"]
    assert state["questionnaire_id"] is None
    assert client.get(f"/api/groups/{group['id']}").json()["questionnaires"] == []

    client.post(url(group), json={"anzahl": 5, "name": "KI-Entwurf"})
    run(answer=json.dumps({"fragen": [{"frage": ""}]}))
    assert client.get(url(group)).json()["status"] == "fehler"


def test_server_error_is_shown(client, group):
    def failing(server, model, prompt):
        raise evaluation.EvaluationError("LLM-Server nicht erreichbar")

    client.post(url(group), json={"anzahl": 5, "name": "KI-Entwurf"})
    service.process_next(failing)
    assert client.get(url(group)).json()["fehler"] == "LLM-Server nicht erreichbar"


def test_discard_keeps_catalog_and_deleted_catalog_is_not_linked(client, group):
    client.post(url(group), json={"anzahl": 3, "name": "KI-Entwurf"})
    run()
    catalog_id = client.get(url(group)).json()["questionnaire_id"]
    assert client.delete(f"/api/questionnaires/{catalog_id}").status_code == 204
    state = client.get(url(group)).json()
    assert state["status"] == "fertig" and state["questionnaire_id"] is None

    client.post(url(group), json={"anzahl": 3, "name": "Zweiter"})
    run()
    assert client.delete(url(group)).status_code == 204
    assert client.get(url(group)).json()["status"] == "keine"
    assert [c["name"] for c in client.get(f"/api/groups/{group['id']}").json()["questionnaires"]] == ["Zweiter"]


def test_discard_while_running_drops_result(client, group):
    client.post(url(group), json={"anzahl": 3, "name": "KI-Entwurf"})

    def discard_meanwhile(server, model, prompt):
        client.delete(url(group))
        return ANSWER

    service.process_next(discard_meanwhile)
    assert client.get(f"/api/groups/{group['id']}").json()["questionnaires"] == []


def test_interrupted_job_is_requeued(client, group):
    client.post(url(group), json={"anzahl": 3, "name": "KI-Entwurf"})
    with service._sessions()() as db:
        job = db.query(service.CatalogGeneration).one()
        job.status = "laeuft"
        db.commit()
    assert service.requeue_interrupted() == 1
    assert client.get(url(group)).json()["status"] == "wartend"


def test_input_validation(client, group):
    assert client.post(url(group), json={"anzahl": 0, "name": "X"}).status_code == 422
    assert client.post(url(group), json={"anzahl": 5, "name": "  "}).status_code == 422
    assert client.post("/api/groups/9999/ki-katalog", json={"anzahl": 5, "name": "X"}).status_code == 404


@pytest.mark.parametrize(
    "answer",
    [
        json.dumps({"fragen": QUESTIONS}),
        json.dumps(QUESTIONS),
        "Gern!\n" + json.dumps({"fragen": QUESTIONS}) + "\nViel Erfolg.",
        "```\n" + json.dumps({"fragen": QUESTIONS}) + "\n```",
    ],
)
def test_extract_json_variants(answer):
    result, _notes = service.parse_answer(answer, 4)
    assert result.ok and len(result.rows) == 4
