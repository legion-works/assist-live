from csv import DictReader
from pathlib import Path
from re import fullmatch

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_recording_label_example_parses_as_csv():
    guide = ROOT / "docs/contributing-recordings.md"
    document = guide.read_text(encoding="utf-8") if guide.is_file() else ""
    _, marker, tail = document.partition("```csv\n")
    assert marker, "the guide needs a copyable CSV label table"
    example, marker, _ = tail.partition("\n```")
    assert marker, "the CSV label table needs a closing fence"
    reader = DictReader(example.splitlines(), strict=True)
    assert reader.fieldnames == ["file", "words", "pause"]
    assert list(reader) == [
        {"file": "01.wav", "words": "lights on", "pause": "no"},
        {
            "file": "16.wav",
            "words": "turn on the [pause] kitchen lights",
            "pause": "yes",
        },
    ]


def test_recording_issue_form_matches_github_schema():
    path = ROOT / ".github/ISSUE_TEMPLATE/recordings.yml"
    form = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert set(form) == {"name", "description", "title", "body"}
    assert isinstance(form["name"], str) and len(form["name"].strip()) > 3
    assert isinstance(form["description"], str) and form["description"].strip()
    assert form["title"] == "[Recordings]: "
    assert isinstance(form["body"], list) and form["body"]

    fields = {}
    for item in form["body"]:
        kind = item["type"]
        assert kind in {"markdown", "checkboxes", "input", "textarea", "upload"}
        attributes = item["attributes"]
        if kind == "markdown":
            assert set(item) == {"type", "attributes"}
            assert set(attributes) == {"value"} and attributes["value"].strip()
            continue
        assert set(item) <= {"type", "id", "attributes", "validations"}
        assert fullmatch(r"[a-zA-Z0-9_-]+", item["id"])
        assert item["id"] not in fields, f"duplicate form ID: {item['id']}"
        assert isinstance(attributes["label"], str) and attributes["label"].strip()
        validations = item.get("validations", {})
        keys = {"required", "accept"} if kind == "upload" else {"required"}
        assert set(validations) <= keys
        assert type(validations.get("required", False)) is bool
        fields[item["id"]] = item

    consent = fields["consent"]
    assert consent["type"] == "checkboxes"
    options = consent["attributes"]["options"]
    assert len(options) == 5
    for option in options:
        assert set(option) == {"label", "required"}
        assert isinstance(option["label"], str) and option["label"].strip()
        assert option["required"] is True
    assert len({option["label"] for option in options}) == len(options)
    assert fields["language_accent"]["type"] == "input"
    assert fields["language_accent"].get("validations", {}).get("required") is not True
    for field in ("device_microphone", "room_type", "phrase_list"):
        assert fields[field]["validations"]["required"] is True
    upload = fields["recordings_zip"]
    assert upload["type"] == "upload"
    assert upload["validations"] == {"required": True, "accept": ".zip"}
