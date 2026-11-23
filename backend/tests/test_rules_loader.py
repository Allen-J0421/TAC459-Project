from app.rules_loader import load_rulebook

from .conftest import FIXTURES


def test_parses_front_matter_and_sections():
    book = load_rulebook(FIXTURES / "laws")
    assert list(book.laws) == ["L12"]  # README.md skipped
    law = book.laws["L12"]
    assert law.title == "Fouls and Misconduct"
    assert law.intro == "Test intro text."
    assert [s.id for s in law.sections] == ["L12.1", "L12.3"]
    assert law.sections[0].title == "Direct free kick"
    assert "### Careless" in law.sections[0].text  # sub-headings stay in their section
    assert book.valid_ids() == {"L12", "L12.1", "L12.3"}
    assert book.title_for("L12.3") == "L12.3 Disciplinary action"
    assert "trips" in book.text_for("L12.1")
    assert "[L12.1] Direct free kick" in book.prompt_context(["L12"])


def test_missing_folder_is_ungrounded(tmp_path):
    book = load_rulebook(tmp_path / "nope")
    assert not book.grounded and book.valid_ids() == set()
