"""Shown names and pins of saved research (D-085), on a temporary file only."""
import json

import pytest

from research_agent import config
from research_agent.agent.labels import Label, LabelError, LabelStore, clean_title

RUN = "20261218-100000_heat-pumps"


def test_no_file_means_original_titles_and_no_pins(tmp_path):
    store = LabelStore(tmp_path / "library.json")
    assert store.all() == {}
    assert store.get(RUN) == Label()


def test_rename_and_pin_are_saved_in_the_file(tmp_path):
    path = tmp_path / "library.json"
    store = LabelStore(path)
    store.rename(RUN, "  Heat   pumps (for Ram) ", original="How do heat pumps work?")
    store.set_pinned(RUN, True)
    assert json.loads(path.read_text(encoding="utf-8")) == {RUN: {"title": "Heat pumps (for Ram)", "pinned": True}}
    assert LabelStore(path).get(RUN) == Label(title="Heat pumps (for Ram)", pinned=True)  # a new reader: survives restarts
    assert not path.with_name("library.json.tmp").exists()                             # the temporary file was swapped in


def test_unpinning_and_the_original_title_leave_no_entry(tmp_path):
    path = tmp_path / "library.json"
    store = LabelStore(path)
    store.set_pinned(RUN, True)
    store.rename(RUN, "Mine", original="How do heat pumps work?")
    store.rename(RUN, "How do heat pumps work?", original="How do heat pumps work?")
    assert store.get(RUN) == Label(title=None, pinned=True)
    store.set_pinned(RUN, False)
    assert json.loads(path.read_text(encoding="utf-8")) == {}


@pytest.mark.parametrize("bad", ["", "   ", "\n\t", "x" * (config.TITLE_MAX_CHARS + 1)])
def test_empty_or_too_long_names_are_refused(tmp_path, bad):
    store = LabelStore(tmp_path / "library.json")
    with pytest.raises(LabelError):
        store.rename(RUN, bad, original="Topic")
    assert not (tmp_path / "library.json").exists()          # nothing written


def test_clean_title_keeps_any_language_and_symbols():
    assert clean_title("  Café — notes \n for Ram ") == "Café — notes for Ram"
    assert clean_title("x" * config.TITLE_MAX_CHARS) == "x" * config.TITLE_MAX_CHARS


def test_forget_removes_only_that_research(tmp_path):
    store = LabelStore(tmp_path / "library.json")
    store.set_pinned(RUN, True)
    store.set_pinned("other", True)
    assert store.forget(RUN) is True
    assert store.forget(RUN) is False
    assert store.all() == {"other": Label(pinned=True)}


def test_a_broken_file_is_reported_not_wiped(tmp_path):
    path = tmp_path / "library.json"
    path.write_text("{not json", encoding="utf-8")
    store = LabelStore(path)
    with pytest.raises(LabelError, match="library.json can't be read"):
        store.all()
    with pytest.raises(LabelError):
        store.set_pinned(RUN, True)
    assert path.read_text(encoding="utf-8") == "{not json"   # left for the user to fix


def test_tests_never_use_the_real_file():
    assert config.LIBRARY_FILE != config.DATA_DIR / "library.json"     # conftest gives each test its own
    assert LabelStore().path == config.LIBRARY_FILE


# --- The server: PATCH /api/topics/{name}, and names in the list (made-up research only) ----

from tests.test_delete import api_client, folders  # noqa: E402,F401  (folders is a pytest fixture)
from tests.test_store import kb  # noqa: E402,F401  (kb is a pytest fixture)

FROGS, TOADS, BEES = "20261218-100000_frogs", "20261218-110000_toads", "20261218-120000_bees"


def three_researches(folders):
    folders.research(FROGS, "Frogs", {"https://frogs.com": ["Frogs are amphibians."]})
    folders.research(TOADS, "Toads", {"https://toads.com": ["Toads are frogs too."]})
    folders.research(BEES, "Bees", {"https://bees.com": ["Bees make honey."]})
    client, _ = api_client(folders)
    return client


def files_of(folders) -> dict[str, bytes]:
    """Every run, report and page file with its exact bytes, to prove nothing else changed."""
    return {f"{d.name}/{path.name}": path.read_bytes() for d in (folders.runs, folders.reports, folders.pages)
            for path in d.glob("*") if path.is_file() and path != config.LIBRARY_FILE}


def test_renaming_changes_only_the_shown_name(folders) -> None:
    client = three_researches(folders)
    before, items_before = files_of(folders), folders.items()

    response = client.patch(f"/api/topics/{FROGS}", json={"title": "  My frog notes "})

    assert response.status_code == 200
    assert response.json()["title"] == "My frog notes" and response.json()["topic"] == "Frogs"
    listed = {t["name"]: t for t in client.get("/api/topics").json()}
    assert listed[FROGS]["title"] == "My frog notes" and listed[TOADS]["title"] == "Toads"
    assert client.get(f"/api/topics/{FROGS}").json()["title"] == "My frog notes"
    assert files_of(folders) == before and folders.items() == items_before   # files and knowledge base untouched
    assert json.loads(config.LIBRARY_FILE.read_text(encoding="utf-8")) == {FROGS: {"title": "My frog notes"}}


def test_pinned_research_comes_first_and_unpin_moves_it_back(folders) -> None:
    client = three_researches(folders)
    names = lambda: [t["name"] for t in client.get("/api/topics").json()]  # noqa: E731
    assert names() == [BEES, TOADS, FROGS]                                  # newest first

    assert client.patch(f"/api/topics/{FROGS}", json={"pinned": True}).json()["pinned"] is True
    client.patch(f"/api/topics/{TOADS}", json={"pinned": True})
    assert names() == [TOADS, FROGS, BEES]                                  # pinned first, each group newest first

    client.patch(f"/api/topics/{TOADS}", json={"pinned": False})
    assert names() == [FROGS, BEES, TOADS]


def test_names_and_pins_survive_a_server_restart(folders) -> None:
    client = three_researches(folders)
    client.patch(f"/api/topics/{BEES}", json={"title": "Honey", "pinned": True})
    restarted, _ = api_client(folders)                                      # a new app reads the same file
    first = restarted.get("/api/topics").json()[0]
    assert (first["name"], first["title"], first["pinned"]) == (BEES, "Honey", True)


@pytest.mark.parametrize("body", [{"title": ""}, {"title": "   "}, {"title": "x" * 121}, {}, {"pinned": "maybe"}])
def test_bad_changes_are_refused_and_nothing_is_saved(folders, body) -> None:
    client = three_researches(folders)
    response = client.patch(f"/api/topics/{FROGS}", json=body)
    assert response.status_code in (400, 422)
    assert not config.LIBRARY_FILE.exists()


@pytest.mark.parametrize("name", ["..%2F.env", "..%5C.env", "C:%5Cx", "nope", "20261218-100000_frogs.json", "%20"])
def test_unsafe_or_unknown_names_are_refused(folders, name) -> None:
    client = three_researches(folders)
    response = client.patch(f"/api/topics/{name}", json={"title": "Hacked", "pinned": True})
    assert response.status_code in (404, 405)
    assert not config.LIBRARY_FILE.exists()


def test_deleting_a_research_removes_its_name_and_pin(folders) -> None:
    client = three_researches(folders)
    client.patch(f"/api/topics/{FROGS}", json={"title": "Mine", "pinned": True})
    client.patch(f"/api/topics/{TOADS}", json={"pinned": True})

    assert client.delete(f"/api/topics/{FROGS}").status_code == 200

    assert json.loads(config.LIBRARY_FILE.read_text(encoding="utf-8")) == {TOADS: {"pinned": True}}


def test_a_broken_names_file_still_lists_research_but_refuses_changes(folders) -> None:
    client = three_researches(folders)
    config.LIBRARY_FILE.write_text("{broken", encoding="utf-8")

    listed = client.get("/api/topics").json()
    response = client.patch(f"/api/topics/{FROGS}", json={"pinned": True})

    assert [t["title"] for t in listed] == ["Bees", "Toads", "Frogs"]      # original titles, nothing pinned
    assert response.status_code == 409 and "library.json can't be read" in response.json()["detail"]
    assert config.LIBRARY_FILE.read_text(encoding="utf-8") == "{broken"     # never wiped
    assert client.delete(f"/api/topics/{FROGS}").status_code == 200          # deleting still works


def test_patch_is_allowed_for_the_react_app_only(folders) -> None:
    client = three_researches(folders)
    def preflight(origin):
        return client.options(f"/api/topics/{FROGS}", headers={"Origin": origin, "Access-Control-Request-Method": "PATCH"})
    assert preflight("http://localhost:5173").status_code == 200
    assert preflight("https://evil.example").status_code == 400
