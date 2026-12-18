"""Tests of the validation of a configuration against its metadata
(`JsonFlexConfig`): types, bounds, mandatory parameters, sizes, lists and
nested parameters, then reading, changing and saving values.

The metadata is a small one written here; the files are temporary.
"""
import json
import math
import os
import sys
import types

import pytest

from json_flex_config import (BadJsonError, BadNameError, BadSequenceSizeError, BadValueTypeError,
                            ConfigError, ConfigErrorGroup, UnknownParamError, JsonFlexConfig, MetadataError,
                            MissingMandatoryError, NotAnObjectError,
                            RegexMismatchError,
                            UnauthorizedValueError, ValueOutOfRangeError)

DEFAULT_LANGUAGE = "en"
DEFAULT_COLUMNS = 6
LABEL = "Name of the library"



METADATA = {
    "name": {"type": str, "mandatory": True, "min_size": 2, "max_size": 10, "label": LABEL},
    "language": {"type": str, "default": DEFAULT_LANGUAGE, "values": ["en", "fr"]},
    "code": {"type": str, "regex": r"^[A-Z]{3}$"},
    "digits": {"type": str, "regex": r"\d+"},
    "nickname": {"type": str, "forbidden_values": ["admin"]},
    "columns": {"type": int, "min": 1, "max": 12, "default": DEFAULT_COLUMNS},
    "ratio": {"type": float, "min": 0, "max": 1},
    "enabled": {"type": bool},
    "folders": {"type": list, "items": str, "min_size": 1, "max_size": 3},
    "color": {"type": list, "items": int, "size": 3},
    "views": {"type": list, "items": {"type": dict, "params": {
        "name": {"type": str, "mandatory": True},
        "kind": {"type": str, "mandatory": True, "values": ("smart", "playlist")},
        "rows": {"type": int, "min": 1},
    }}},
    "window": {"type": dict, "params": {
        "width": {"type": int, "mandatory": True, "min": 100},
        "title": {"type": str},
    }},
    "notes": {"type": list},
}
NAME = "library"
VIEW = {"name": "Seen", "kind": "smart"}


def configuration(**values):
    """A valid configuration, with other values put in it."""
    return {"name": NAME, **values}


def loaded(**values):
    config = JsonFlexConfig(METADATA)
    config.load_text(json.dumps(configuration(**values)))
    return config


# --- A configuration that is valid ---


@pytest.mark.parametrize("values", [
    {},
    {"language": "fr", "code": "ABC", "nickname": "guest", "enabled": True},
    {"columns": 1}, {"columns": 12}, {"ratio": 0.0}, {"ratio": 1.0},
    {"name": "ab"}, {"name": "ten chars!"},
    {"folders": ["a"]}, {"folders": ["a", "b", "c"]}, {"color": [10, 20, 30]},
    {"views": []}, {"views": [VIEW, {"name": "To see", "kind": "playlist", "rows": 1}]},
    {"window": {"width": 100}}, {"window": {"width": 800, "title": "Main"}},
])
def test_accepts_a_configuration_that_follows_its_metadata(values):
    """Bounds and sizes are accepted at their limits; a parameter that is
    not mandatory may be left out."""
    JsonFlexConfig(METADATA).load_config(configuration(**values))


# --- A configuration that is refused ---


@pytest.mark.parametrize("config, error", [
    ({}, MissingMandatoryError),
    (configuration(colour="blue"), BadNameError),
])
def test_refuses_a_missing_mandatory_parameter_and_an_unknown_one(config, error):
    with pytest.raises(error):
        JsonFlexConfig(METADATA).load_config(config)


@pytest.mark.parametrize("values", [
    {"name": 3}, {"columns": "6"}, {"columns": 6.0}, {"columns": True},
    {"enabled": 1}, {"enabled": "true"}, {"ratio": "half"}, {"ratio": True},
    {"folders": "a"}, {"window": [100]}, {"views": {"name": "Seen"}},
])
def test_refuses_a_value_of_another_type(values):
    """The type is the exact one: a boolean is not taken for a number, nor
    a number for a boolean."""
    with pytest.raises(BadValueTypeError):
        JsonFlexConfig(METADATA).load_config(configuration(**values))


def test_takes_a_whole_number_for_a_decimal_one():
    """
    Given a settings file written by hand, where a decimal setting is
    written as a whole number (« 1 » for « 1.0 »)
    When it is loaded
    Then the setting is read as the decimal it stands for: it was refused,
    and the whole file with it.
    """
    config = JsonFlexConfig(METADATA)

    config.load_text(json.dumps(configuration(ratio=1)))

    assert config.get_value("ratio") == 1.0
    assert type(config.get_value("ratio")) is float


@pytest.mark.parametrize("values", [{"folders": ["a", 2]}, {"color": [10, "20", 30]}])
def test_refuses_a_list_that_holds_an_item_of_another_type(values):
    with pytest.raises(BadValueTypeError):
        JsonFlexConfig(METADATA).load_config(configuration(**values))


@pytest.mark.parametrize("values", [
    {"columns": 0}, {"columns": 13}, {"ratio": -0.1}, {"ratio": 1.5},
])
def test_refuses_a_number_out_of_its_bounds(values):
    with pytest.raises(ValueOutOfRangeError):
        JsonFlexConfig(METADATA).load_config(configuration(**values))


@pytest.mark.parametrize("values", [
    {"name": "a"}, {"name": "eleven char"},
    {"folders": []}, {"folders": ["a", "b", "c", "d"]},
    {"color": [10, 20]}, {"color": [10, 20, 30, 40]},
])
def test_refuses_a_text_or_a_list_of_the_wrong_size(values):
    with pytest.raises(BadSequenceSizeError):
        JsonFlexConfig(METADATA).load_config(configuration(**values))


@pytest.mark.parametrize("values", [{"language": "de"}, {"nickname": "admin"}])
def test_refuses_a_value_that_is_not_allowed_or_is_forbidden(values):
    with pytest.raises(UnauthorizedValueError):
        JsonFlexConfig(METADATA).load_config(configuration(**values))


@pytest.mark.parametrize("code", ["abc", "AB", "ABCD"])
def test_refuses_a_text_that_does_not_match_its_pattern(code):
    with pytest.raises(RegexMismatchError):
        JsonFlexConfig(METADATA).load_config(configuration(code=code))


# --- Parameters inside a parameter: a dictionary, a list of dictionaries ---


@pytest.mark.parametrize("values, error", [
    ({"window": {}}, MissingMandatoryError),
    ({"window": {"width": 800, "height": 600}}, BadNameError),
    ({"window": {"width": "800"}}, BadValueTypeError),
    ({"window": {"width": 50}}, ValueOutOfRangeError),
    ({"views": [{"name": "Seen"}]}, MissingMandatoryError),
    ({"views": [VIEW, {"name": "To see", "kind": "list"}]}, UnauthorizedValueError),
    ({"views": [dict(VIEW, icon="star")]}, BadNameError),
    ({"views": [dict(VIEW, rows="2")]}, BadValueTypeError),
    ({"views": [dict(VIEW, rows=0)]}, ValueOutOfRangeError),
])
def test_applies_the_rules_of_the_parameters_inside_a_parameter(values, error):
    with pytest.raises(error):
        JsonFlexConfig(METADATA).load_config(configuration(**values))


def test_names_the_parameter_and_where_it_is_when_it_refuses_it():
    with pytest.raises(ConfigError) as refusal:
        JsonFlexConfig(METADATA).load_config(configuration(window={"width": "800"}))

    assert "width" in str(refusal.value)
    assert "window" in str(refusal.value)


@pytest.mark.parametrize("values, error", [
    ({"columns": "6"}, BadValueTypeError),
    ({"ratio": 1.5}, ValueOutOfRangeError),
])
def test_quotes_once_the_name_and_the_value_it_refuses(values, error):
    """The name was written between two pairs of quotes in some messages,
    and the value opened a quote it did not close in others."""
    (param, value), = values.items()

    with pytest.raises(error) as refusal:
        JsonFlexConfig(METADATA).load_config(configuration(**values))

    message = str(refusal.value)
    assert f'"{param}"' in message and '""' not in message
    assert f'"{value}"' in message


# --- Reading values ---


def test_returns_the_value_the_configuration_gives():
    assert loaded(columns=4).get_value("columns") == 4


def test_returns_the_default_value_of_a_parameter_that_is_left_out():
    config = loaded()

    assert config.get_value("language") == DEFAULT_LANGUAGE
    assert config.get_value("columns") == DEFAULT_COLUMNS


def test_returns_nothing_for_a_parameter_left_out_that_has_no_default_value():
    assert loaded().get_value("code") is None


def test_returns_a_list_as_a_list_that_can_be_given_back():
    """
    Given a configuration that holds a list
    When the list is read, then given back as it was read
    Then it is read as a list, and taken back: what is read is what can be
    given. It was read as a tuple, which no parameter takes, and only at
    the first level: the lists a list holds were read as lists.
    """
    config = loaded(folders=["a", "b"], notes=[[1], [2]])

    folders, notes = config.get_value("folders"), config.get_value("notes")
    config.set_value("folders", folders)
    config.set_value("notes", notes)

    assert type(folders) is list and type(notes) is list and type(notes[0]) is list
    assert config.get_value("folders") == ["a", "b"]
    assert config.get_value("notes") == [[1], [2]]


def test_keeps_its_list_when_the_list_it_gave_is_changed():
    """What is read is a copy: a value is changed by `set_value`, which
    checks it."""
    config = loaded(folders=["a", "b"])

    config.get_value("folders").append(3)

    assert config.get_value("folders") == ["a", "b"]


def test_keeps_its_views_when_a_view_it_gave_is_changed():
    """
    Given a configuration that holds a view
    When the view it gave is changed in place, or the window it gave
    Then the configuration still holds what it held: a value is changed
    only by `set_value`, which checks it. The items of what was read were
    the dicts of the configuration, which changed with them unchecked.
    """
    config = loaded(views=[VIEW], window={"width": 800})

    config.get_value("views")[0]["kind"] = "anything"
    config.get_value("window")["width"] = 1

    assert config.get_value("views") == [VIEW]
    assert config.get_value("window") == {"width": 800}


def test_keeps_the_views_it_was_given_when_they_are_changed_afterwards():
    """
    Given views given to the configuration
    When they are changed afterwards
    Then the configuration holds what it was given and checked: it shared
    the dicts with whoever gave them.
    """
    config = loaded()
    views = [dict(VIEW)]
    config.set_value("views", views)

    views[0]["kind"] = "anything"

    assert config.get_value("views") == [VIEW]


def test_returns_the_label_of_a_parameter():
    assert loaded().get_label("name") == LABEL
    assert loaded().get_label("code") is None


@pytest.fixture
def config_file(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(configuration(columns=4)), encoding="utf-8")
    return path


BYTE_ORDER_MARK = b"\xef\xbb\xbf"


def test_reads_a_file_an_editor_of_windows_began_with_a_byte_order_mark(tmp_path):
    """
    Given a settings file written by an editor of Windows, which begins
    with the three bytes of a UTF-8 byte order mark
    When it is loaded
    Then it is read as any other file. The mark raised « Unexpected UTF-8
    BOM », and nothing told which file was at fault.
    """
    path = tmp_path / "config.json"
    path.write_text(json.dumps(configuration(columns=4)), encoding="utf-8-sig")
    config = JsonFlexConfig(METADATA)

    config.load_file(str(path))

    assert config.get_value("columns") == 4


def test_names_the_file_and_the_line_of_a_file_that_is_not_json(tmp_path):
    """
    Given a settings file that is not JSON, as a comma forgotten by hand
    When it is loaded
    Then the error is one of the configuration, which tells the file and the
    line: it raised the error of the JSON reader, which named neither.
    """
    path = tmp_path / "theme.json"
    path.write_text('{\n    "language": "fr"\n    "columns": 4\n}', encoding="utf-8")
    config = JsonFlexConfig(METADATA)

    with pytest.raises(ConfigError) as error:
        config.load_file(str(path))

    assert str(path) in str(error.value)
    assert "line 3" in str(error.value)


def test_writes_no_byte_order_mark_of_its_own_when_it_saves(tmp_path):
    """The mark is read, never written: a file it saves is plain
    UTF-8, whatever the file it was loaded from held."""
    path = tmp_path / "config.json"
    path.write_text(json.dumps(configuration(columns=4)), encoding="utf-8-sig")
    config = JsonFlexConfig(METADATA)
    config.load_file(str(path))

    config.save()

    assert not path.read_bytes().startswith(BYTE_ORDER_MARK)


def test_raises_unknown_param_when_an_unknown_parameter_is_read(config_file):
    config = JsonFlexConfig(METADATA)
    config.load_file(str(config_file))

    with pytest.raises(UnknownParamError):
        config.get_value("colour")
    with pytest.raises(UnknownParamError):
        config.get_label("colour")


# --- Changing and saving values ---


def test_changes_a_value(config_file):
    config = JsonFlexConfig(METADATA)
    config.load_file(str(config_file))

    config.set_value("columns", 8)

    assert config.get_value("columns") == 8


@pytest.mark.parametrize("param, value, error", [
    ("columns", 99, ValueOutOfRangeError),
    ("columns", "8", BadValueTypeError),
    ("language", "de", UnauthorizedValueError),
    ("name", None, MissingMandatoryError),
    ("colour", "blue", UnknownParamError),
])
def test_keeps_the_former_value_when_the_new_one_is_refused(config_file, param, value, error):
    config = JsonFlexConfig(METADATA)
    config.load_file(str(config_file))
    before = dict(config.get_config())

    with pytest.raises(error):
        config.set_value(param, value)

    assert config.get_config() == before


def test_writes_nothing_to_the_file_until_it_is_saved(config_file):
    config = JsonFlexConfig(METADATA)
    config.load_file(str(config_file))

    config.set_value("columns", 8)

    assert json.loads(config_file.read_text(encoding="utf-8"))["columns"] == 4


def test_saves_the_changed_values_to_the_file_it_was_loaded_from(config_file):
    config = JsonFlexConfig(METADATA)
    config.load_file(str(config_file))
    config.set_value("columns", 8)

    config.save()

    assert json.loads(config_file.read_text(encoding="utf-8")) == configuration(columns=8)


def test_comes_back_to_the_values_last_saved_when_changes_are_discarded(config_file):
    config = JsonFlexConfig(METADATA)
    config.load_file(str(config_file))
    config.set_value("columns", 8)
    config.set_value("language", "fr")

    config.discard_changes()

    assert config.get_value("columns") == 4
    assert config.get_value("language") == DEFAULT_LANGUAGE


def test_keeps_the_saved_values_when_changes_are_discarded_after_saving(config_file):
    config = JsonFlexConfig(METADATA)
    config.load_file(str(config_file))
    config.set_value("columns", 8)
    config.save()

    config.discard_changes()

    assert config.get_value("columns") == 8


# --- Cases that used to fail with an error of another kind ---


def test_accepts_a_list_whose_items_have_no_rule():
    """« items » is optional for a list: without it, any item goes."""
    JsonFlexConfig(METADATA).load_config(configuration(notes=["anything", 2]))


def test_refuses_as_a_configuration_error_a_list_item_that_is_not_a_dictionary():
    with pytest.raises(BadValueTypeError):
        JsonFlexConfig(METADATA).load_config(configuration(views=[3]))


def test_raises_unknown_param_when_the_configuration_was_not_loaded_from_a_file():
    with pytest.raises(UnknownParamError):
        loaded().get_value("colour")


def test_raises_unknown_param_for_the_label_of_an_unknown_parameter_without_a_file():
    with pytest.raises(UnknownParamError):
        loaded().get_label("colour")


def test_names_the_file_of_an_unknown_parameter_when_there_is_one(tmp_path):
    file = tmp_path / "config.json"
    file.write_text(json.dumps(configuration()), encoding="utf-8")
    config = JsonFlexConfig(METADATA)
    config.load_file(str(file))

    with pytest.raises(UnknownParamError, match="config.json"):
        config.get_value("colour")


# --- What the errors say: the preferences show it to the user ---


def test_names_the_parameter_whose_value_does_not_match_its_pattern():
    with pytest.raises(RegexMismatchError) as raised:
        JsonFlexConfig(METADATA).load_config(configuration(code="abc"))

    assert '"code"' in str(raised.value)


def test_tells_which_values_a_parameter_may_take():
    with pytest.raises(UnauthorizedValueError) as raised:
        JsonFlexConfig(METADATA).load_config(configuration(language="de"))

    assert "expecting one of ['en', 'fr']" in str(raised.value)


def test_closes_the_quotes_around_what_holds_a_parameter_whose_value_is_not_allowed():
    with pytest.raises(UnauthorizedValueError) as raised:
        JsonFlexConfig(METADATA).load_config(
            configuration(views=[{"name": "To see", "kind": "list"}]))

    assert str(raised.value).count('"') % 2 == 0


# --- Defects found when the library was made ready to be published ---


def test_changes_and_discards_a_value_of_a_configuration_given_as_a_dictionary():
    """
    Given a configuration given as a dictionary, not read from JSON
    When a value is changed, then the change discarded
    Then both work: the state that keeps the values to come back to was
    only set when a configuration was read from JSON.
    """
    config = JsonFlexConfig(METADATA)
    config.load_config(configuration())

    config.set_value("columns", 4)
    assert config.get_value("columns") == 4
    config.discard_changes()

    assert config.get_value("columns") == DEFAULT_COLUMNS


def test_names_the_list_and_the_place_of_an_item_it_refuses():
    """The place of an item in a list was written as the whole item, and the
    name of the list was left out."""
    with pytest.raises(MissingMandatoryError) as refusal:
        JsonFlexConfig(METADATA).load_config(
            configuration(views=[VIEW, {"name": "To see"}]))

    message = str(refusal.value)
    assert "views[1]" in message
    assert "To see" not in message


def test_accepts_a_list_of_dictionaries_whose_items_have_no_rule():
    """A list of dictionaries described without the rules of their keys
    raised a `KeyError`."""
    config = JsonFlexConfig({"items": {"type": list, "items": {"type": dict}}})

    config.load_config({"items": [{"any": 1}]})
    with pytest.raises(BadValueTypeError):
        config.load_config({"items": [3]})


def test_takes_whole_numbers_for_the_decimals_of_a_list():
    """A whole number is taken for a decimal one in a parameter, and was
    refused in a list of decimals."""
    config = JsonFlexConfig({"weights": {"type": list, "items": float}})

    config.load_text('{"weights": [1, 0.5]}')

    weights = config.get_value("weights")
    assert weights == [1.0, 0.5] and type(weights[0]) is float


def test_keeps_its_values_when_the_configuration_it_gave_is_changed():
    """`get_config` gave the dictionary the object holds: changed in place,
    it escaped the checks and the changes could not be discarded."""
    config = loaded(columns=4)

    config.get_config()["columns"] = "many"

    assert config.get_value("columns") == 4


def test_keeps_its_values_when_the_configuration_it_was_given_is_changed():
    """`load_config` kept the dictionary of the caller, and changed it: a whole
    number written for a decimal became a decimal in the caller's hands."""
    given = configuration(columns=4, ratio=1)
    config = JsonFlexConfig(METADATA)

    config.load_config(given)
    given["columns"] = "many"

    assert config.get_value("columns") == 4
    assert type(given["ratio"]) is int


def test_refuses_plainly_to_save_a_configuration_that_has_no_file():
    """With no file given and none loaded, saving failed on `open(None)`."""
    config = JsonFlexConfig(METADATA)
    config.load_config(configuration())

    with pytest.raises(ValueError, match="file"):
        config.save()


def test_leaves_the_file_as_it_was_when_saving_fails(config_file, monkeypatch):
    """The file was emptied before the text to write was made: a failure
    then left an empty file, and the next start found no configuration."""
    config = JsonFlexConfig(METADATA)
    config.load_file(config_file)
    before = config_file.read_bytes()
    config.set_value("columns", 5)

    def failing_dumps(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(json, "dumps", failing_dumps)
    with pytest.raises(RuntimeError):
        config.save()

    assert config_file.read_bytes() == before


@pytest.mark.parametrize("written", ["null", "12", '["name"]', '"name"'])
def test_refuses_a_configuration_that_is_not_an_object(written):
    """A file may hold any value of JSON, and the rules are those of an
    object: another value failed on an error that was not of the
    configuration."""
    with pytest.raises(NotAnObjectError, match="JSON object"):
        JsonFlexConfig(METADATA).load_text(written)


@pytest.mark.parametrize("written", [
    pytest.param("[" * 100_000, id="values_too_deep"),
    pytest.param('{"columns": ' + "1" * 5_000 + "}", id="number_too_long"),
])
def test_names_the_file_the_json_reader_gives_up_on(tmp_path, written):
    """The reader tells by other errors than the one of a file that is not
    JSON the values held too deep and the numbers too long to read."""
    path = tmp_path / "config.json"
    path.write_text(written, encoding="utf-8")

    with pytest.raises(ConfigError, match="config.json"):
        JsonFlexConfig(METADATA).load_file(path)


def test_names_the_file_given_as_a_path_object_when_a_parameter_is_unknown(config_file):
    """The file was joined to the message as a text: given as a `Path`, the
    error of an unknown parameter failed on a `TypeError`."""
    config = JsonFlexConfig(METADATA)
    config.load_file(config_file)

    with pytest.raises(UnknownParamError, match="config.json"):
        config.get_value("unknown")


# --- What the library promises from its first published version ---


def test_matches_a_pattern_against_the_whole_text():
    """Only the beginning of the text was matched: digits followed by
    letters passed a pattern of digits."""
    assert loaded(digits="123").get_value("digits") == "123"
    with pytest.raises(RegexMismatchError):
        loaded(digits="123abc")


@pytest.mark.parametrize("values", [
    {"name": None}, {"language": None}, {"code": None}, {"window": None},
    {"window": {"width": None}}, {"window": {"width": 800, "title": None}},
    {"folders": ["a", None]},
    {"views": [{"name": "Seen", "kind": "smart", "rows": None}]},
])
def test_refuses_null_wherever_a_value_is_expected(values):
    """
    Given a parameter of any level, mandatory or not, with a default value
    or not
    When the file sets it to null
    Then the file is refused, and the error tells null as the file writes
    it: null is a value of no type, and a parameter that has no value is
    left out. Null stood for a parameter left out, except in a list.
    """
    with pytest.raises(BadValueTypeError, match="null"):
        loaded(**values)


def test_reads_the_default_value_of_a_parameter_that_was_unset():
    config = loaded(columns=4)

    config.unset_value("columns")

    assert config.get_value("columns") == DEFAULT_COLUMNS


def test_leaves_out_of_the_file_a_parameter_that_was_unset(config_file):
    """A parameter that has no value is left out of the file: the files the
    library writes tell it in one way only."""
    config = JsonFlexConfig(METADATA)
    config.load_file(config_file)
    config.set_value("columns", 4)

    config.unset_value("columns")
    config.save()

    assert "columns" not in json.loads(config_file.read_text(encoding="utf-8"))


def test_gives_back_its_value_to_an_unset_parameter_when_changes_are_discarded():
    config = loaded(columns=4)

    config.unset_value("columns")
    config.discard_changes()

    assert config.get_value("columns") == 4


@pytest.mark.parametrize("param, error", [("name", MissingMandatoryError),
                                          ("colour", UnknownParamError)])
def test_refuses_to_unset_a_mandatory_parameter_or_an_unknown_one(param, error):
    config = loaded()

    with pytest.raises(error):
        config.unset_value(param)

    assert config.get_config() == configuration()


@pytest.mark.parametrize("number", ["NaN", "Infinity", "-Infinity"])
def test_refuses_a_file_that_holds_a_number_json_does_not_know(number):
    """The JSON reader of Python takes them: such a number passed every
    bound, and was written back to a file other readers refuse."""
    with pytest.raises(BadJsonError, match=number):
        JsonFlexConfig(METADATA).load_text(
            '{"name": "library", "ratio": %s}' % number)


@pytest.mark.parametrize("param, value, error", [
    ("ratio", float("nan"), UnauthorizedValueError),
    ("ratio", float("inf"), ValueOutOfRangeError),
    ("notes", [1.5, float("-inf")], UnauthorizedValueError),
    ("window", {"width": 100, "title": float("nan")}, BadValueTypeError),
])
def test_refuses_to_be_given_a_number_json_does_not_know(param, value, error):
    """Wherever it stands, under a rule or in a list no rule describes. Where
    a decimal is expected, it is a value that is not allowed, of the right
    type: it was told as a value of another type. An infinite one is first
    over the bound of a parameter that has one."""
    config = loaded()

    with pytest.raises(error):
        config.set_value(param, value)


def test_tells_why_a_number_json_does_not_know_is_refused():
    with pytest.raises(UnauthorizedValueError, match='"ratio".*nan.*JSON'):
        loaded().set_value("ratio", float("nan"))


def test_tells_a_text_that_is_not_json_as_an_error_of_the_configuration():
    """A text loaded without a file raised the error of the JSON reader."""
    with pytest.raises(BadJsonError, match="line 1"):
        JsonFlexConfig(METADATA).load_text('{"name": ')


@pytest.mark.parametrize("metadata", [
    pytest.param({"columns": {"default": 6}}, id="no_type"),
    pytest.param({"columns": {"type": int, "min": 1, "default": 0}}, id="default_out_of_bounds"),
    pytest.param({"language": {"type": str, "default": 3}}, id="default_of_another_type"),
    pytest.param({"views": {"type": list, "default": [{"name": "All"}], "items": {
        "type": dict, "params": {"name": {"type": str}, "kind": {"type": str, "mandatory": True}}}}},
        id="default_that_misses_a_mandatory_key"),
    pytest.param({"window": {"type": dict, "params": {
        "width": {"type": int, "default": 800}}}}, id="default_inside_a_dictionary"),
    pytest.param({"views": {"type": list, "items": {"type": dict, "params": {
        "rows": {"type": int, "default": 1}}}}}, id="default_inside_the_items_of_a_list"),
    pytest.param({"window": {"type": dict, "params": {"width": {"min": 100}}}},
                 id="no_type_inside_a_dictionary"),
])
def test_refuses_metadata_that_are_wrong_when_it_is_built(metadata):
    """
    Given metadata that miss a type, whose default value breaks its own
    rules, or that give a default value to a parameter inside another
    When the configuration is built
    Then the error is told at once, as one of the program and not of a
    configuration: it came out later, on the file of a user, or never.
    """
    with pytest.raises(MetadataError) as refusal:
        JsonFlexConfig(metadata)

    assert not isinstance(refusal.value, ConfigError)


def test_reads_as_a_decimal_a_default_value_written_as_a_whole_number():
    config = JsonFlexConfig({"ratio": {"type": float, "default": 1}})
    config.load_config({})

    assert type(config.get_value("ratio")) is float


def test_keeps_its_default_values_when_the_metadata_are_changed_afterwards():
    metadata = {"folders": {"type": list, "items": str, "default": ["a"]}}
    config = JsonFlexConfig(metadata)
    config.load_config({})

    metadata["folders"]["default"].append("b")

    assert config.get_value("folders") == ["a"]


@pytest.mark.parametrize("rules", [
    pytest.param({"type": str, "minsize": 2}, id="unknown_rule"),
    pytest.param({"type": str, "ui": "Select"}, id="key_of_the_application_among_the_rules"),
    pytest.param({"type": str, "custom": "Select"}, id="custom_that_is_not_a_dictionary"),
    pytest.param({"type": list, "items": {"type": dict, "ui": "Rows"}},
                 id="key_of_the_application_among_the_rules_of_items"),
    pytest.param({"type": tuple}, id="type_json_does_not_have"),
    pytest.param({"type": "str"}, id="type_given_by_its_name"),
    pytest.param({"type": str, "mandatory": "yes"}, id="mandatory_that_is_not_a_boolean"),
    pytest.param({"type": str, "mandatory": True, "default": "en"}, id="mandatory_with_a_default"),
    pytest.param({"type": str, "default": None}, id="default_that_is_null"),
    pytest.param({"type": str, "check": print},
                 id="rule_of_its_own_the_library_no_longer_has"),
    pytest.param({"type": str, "values": "en"}, id="values_that_are_not_a_list"),
    pytest.param({"type": str, "values": ["en", 3]}, id="value_of_another_type"),
    pytest.param({"type": str, "forbidden_values": [None]}, id="forbidden_value_of_another_type"),
    pytest.param({"type": str, "values": ["en", "fr"], "forbidden_values": ["fr"]},
                 id="value_both_allowed_and_forbidden"),
    pytest.param({"type": str, "values": {"en": "English", 3: "Three"}},
                 id="value_of_another_type_in_a_dictionary"),
    pytest.param({"type": str, "forbidden_values": {"en": "English"}},
                 id="forbidden_values_given_names"),
    pytest.param({"type": str, "size": -1}, id="negative_size"),
    pytest.param({"type": str, "min_size": 2.0}, id="size_that_is_not_whole"),
    pytest.param({"type": list, "max_size": True}, id="size_that_is_a_boolean"),
    pytest.param({"type": str, "size": 3, "min_size": 2}, id="size_with_a_bound_of_size"),
    pytest.param({"type": list, "min_size": 4, "max_size": 3}, id="sizes_the_wrong_way_round"),
    pytest.param({"type": str, "regex": "[A-"}, id="pattern_that_cannot_be_read"),
    pytest.param({"type": str, "regex": 3}, id="pattern_that_is_not_a_text"),
    pytest.param({"type": int, "min": "1"}, id="bound_that_is_not_a_number"),
    pytest.param({"type": float, "max": float("nan")}, id="bound_that_is_not_a_number_at_all"),
    pytest.param({"type": int, "min": 12, "max": 1}, id="bounds_the_wrong_way_round"),
    pytest.param({"type": int, "regex": r"\d+"}, id="pattern_for_a_number"),
    pytest.param({"type": str, "min": 1}, id="bound_for_a_text"),
    pytest.param({"type": bool, "max": 1}, id="bound_for_a_boolean"),
    pytest.param({"type": dict, "size": 2}, id="size_for_a_dictionary"),
    pytest.param({"type": str, "items": str}, id="items_for_a_text"),
    pytest.param({"type": list, "params": {"rows": {"type": int}}}, id="params_for_a_list"),
    pytest.param({"type": list, "content": str}, id="former_name_of_items"),
    pytest.param({"type": list, "items": "str"}, id="items_of_a_type_given_by_its_name"),
    pytest.param({"type": list, "items": tuple}, id="items_of_a_type_json_does_not_have"),
    pytest.param({"type": list, "items": {"type": dict, "mandatory": True}},
                 id="items_given_a_rule_they_do_not_take"),
    pytest.param({"type": dict, "params": str}, id="dictionary_described_by_a_type"),
    pytest.param({"type": dict, "params": {"width": {"type": int, "maxi": 9}}},
                 id="unknown_rule_inside_a_dictionary"),
    pytest.param({"type": list, "items": {"type": dict, "params": {
        "rows": {"type": int, "min": "1"}}}}, id="wrong_rule_inside_the_items_of_a_list"),
])
def test_refuses_rules_that_could_not_be_applied_as_they_read(rules):
    """
    Given a rule the library does not know, one whose value is not what the
    rule takes, one that is not for the type of its parameter, or two rules
    that no value can follow together
    When the configuration is built
    Then the error is told at once, as one of the program. An unknown rule
    was left aside without a word, so that a rule misspelt was not applied;
    a wrong one failed on the file of a user, or never.
    """
    with pytest.raises(MetadataError) as refusal:
        JsonFlexConfig({"param": rules})

    assert not isinstance(refusal.value, ConfigError)


def test_refuses_a_parameter_whose_name_is_not_a_text():
    with pytest.raises(MetadataError):
        JsonFlexConfig({3: {"type": int}})


def test_names_the_place_of_a_wrong_rule_inside_the_items_of_a_list():
    metadata = {"views": {"type": list, "items": {"type": dict, "params": {
        "rows": {"type": int, "minimum": 1}}}}}

    with pytest.raises(MetadataError, match=r'views\[\]\.rows.*minimum'):
        JsonFlexConfig(metadata)


def test_leaves_to_the_application_what_it_keeps_in_custom():
    """
    Given metadata that hold, at every level, what the application adds for
    itself (the widget a parameter is edited with, for one), in `"custom"`
    When the configuration is built
    Then it is accepted, the rules beside it are applied, and the
    application finds what it added where it put it. Whatever key the
    library did not know was left aside, a rule misspelt among them.
    """
    metadata = {
        "columns": {"type": int, "max": 12, "custom": {"ui": "Spin"}},
        "window": {"type": dict, "custom": {"ui": "Group"}, "params": {
            "width": {"type": int, "custom": {"ui": "Spin", "unit": "pixels"}}}},
        "views": {"type": list, "items": {"type": dict, "custom": {"ui": "Rows"}, "params": {
            "rows": {"type": int, "custom": {}}}}},
    }
    config = JsonFlexConfig(metadata)

    config.load_config({"columns": 12, "window": {"width": 800}, "views": [{"rows": 2}]})
    with pytest.raises(ValueOutOfRangeError):
        config.set_value("columns", 13)
    assert config.get_metadata()["columns"]["custom"]["ui"] == "Spin"


@pytest.mark.parametrize("rules, value", [
    ({"type": float, "min": 0, "max": math.inf}, 1e300),
    ({"type": float, "values": [0, 1]}, 1),
    ({"type": bool}, True),
    ({"type": list, "items": bool}, [True, False]),
    ({"type": list, "items": dict}, [{"any": 1}]),
    ({"type": str, "mandatory": False, "default": "en"}, "fr"),
])
def test_accepts_rules_that_are_unusual_and_right(rules, value):
    """A bound may be infinite, which a value may not; a whole number
    stands for a decimal in the values allowed as in a configuration."""
    JsonFlexConfig({"param": rules}).load_config({"param": value})


@pytest.mark.parametrize("values, param, context", [
    ({"columns": 99}, "columns", ""),
    ({"colour": "blue"}, "colour", ""),
    ({"folders": ["a", 3]}, "folders[1]", ""),
    ({"window": {"width": 50}}, "width", "window"),
    ({"views": [VIEW, {"name": "Seen"}]}, "kind", "views[1]"),
])
def test_tells_which_parameter_an_error_is_about_and_what_holds_it(values, param, context):
    """
    Given a configuration that breaks a rule, at any depth
    When the error is caught
    Then it tells the parameter and what holds it apart from its message:
    a screen of settings shows the field that is wrong. It had the message
    only, and the names were to be read in its words.
    """
    with pytest.raises(ConfigError) as refusal:
        loaded(**values)

    assert (refusal.value.param, refusal.value.context) == (param, context)


def test_tells_no_parameter_for_an_error_that_is_about_none():
    with pytest.raises(BadJsonError) as refusal:
        JsonFlexConfig(METADATA).load_text('{"name": ')

    assert (refusal.value.param, refusal.value.context) == (None, "")


SEVERAL_ERRORS = {"columns": 99, "colour": "blue", "language": "de",
                  "window": {"width": 50, "height": 600},
                  "views": [VIEW, {"name": 3}]}
# The error of each parameter of `SEVERAL_ERRORS`, with what holds it. The
# name of the library is missing too
ALL_OF_THEM = {
    (MissingMandatoryError, "name", ""), (BadNameError, "colour", ""),
    (ValueOutOfRangeError, "columns", ""), (UnauthorizedValueError, "language", ""),
    (BadNameError, "height", "window"), (ValueOutOfRangeError, "width", "window"),
    (MissingMandatoryError, "kind", "views[1]"), (BadValueTypeError, "name", "views[1]"),
}


def test_tells_every_error_of_a_configuration_that_has_several():
    """
    Given a configuration that breaks the rules of several parameters, at
    several depths
    When it is loaded
    Then one error tells them all, each on a line of its message and each
    as an error of its own: a file written by hand is corrected in one
    go. The first error alone was told, and the next one at the next try.
    """
    with pytest.raises(ConfigErrorGroup) as refusal:
        JsonFlexConfig(METADATA).load_text(json.dumps(SEVERAL_ERRORS))

    errors = refusal.value.errors
    assert {(type(error), error.param, error.context) for error in errors} == ALL_OF_THEM
    assert str(refusal.value).splitlines() == [str(error) for error in errors]
    assert isinstance(refusal.value, ConfigError)


def test_tells_one_error_as_itself():
    """A configuration that breaks one rule raises the error of that rule,
    which holds itself alone: what reads the errors of a configuration
    reads them the same way whether there is one or several."""
    with pytest.raises(ValueOutOfRangeError) as refusal:
        loaded(columns=99)

    assert refusal.value.errors == (refusal.value,)


def test_keeps_its_values_when_a_value_given_has_several_errors():
    config = loaded(window={"width": 800})

    with pytest.raises(ConfigErrorGroup) as refusal:
        config.set_value("window", {"width": 50, "height": 600})

    assert len(refusal.value.errors) == 2
    assert config.get_value("window") == {"width": 800}


def test_tells_every_wrong_default_value_as_an_error_of_the_program():
    metadata = {"columns": {"type": int, "max": 12, "default": 99},
                "language": {"type": str, "values": ["en"], "default": "de"}}

    with pytest.raises(MetadataError, match="(?s)columns.*language"):
        JsonFlexConfig(metadata)


@pytest.mark.parametrize("load_another", [
    lambda config: config.load_text(json.dumps(configuration(columns=3))),
    lambda config: config.load_config(configuration(columns=3)),
], ids=["load_text", "load_config"])
def test_saves_to_no_file_a_configuration_that_came_from_none(config_file, load_another):
    """
    Given a configuration loaded from a file, then another one that comes
    from a text or from a dictionary
    When it is saved without a file being given
    Then saving is refused, and the file holds what it held: it was
    written over with a configuration that did not come from it.
    """
    config = JsonFlexConfig(METADATA)
    config.load_file(config_file)
    before = config_file.read_bytes()

    load_another(config)
    with pytest.raises(ValueError, match="file"):
        config.save()

    assert config_file.read_bytes() == before


def test_keeps_its_file_when_another_configuration_is_refused(config_file):
    config = JsonFlexConfig(METADATA)
    config.load_file(config_file)

    with pytest.raises(ConfigError):
        config.load_text(json.dumps(configuration(columns=99)))
    config.set_value("columns", 5)
    config.save()

    assert json.loads(config_file.read_text(encoding="utf-8"))["columns"] == 5


def test_tells_an_unknown_parameter_in_the_words_of_the_other_errors(config_file):
    """Its message said « Param » and « option » where the others say
    « Parameter », and it was built with the file before the parameter,
    the other way round from every other error."""
    config = JsonFlexConfig(METADATA)
    config.load_file(config_file)

    with pytest.raises(UnknownParamError) as refusal:
        config.get_value("colour")

    assert str(refusal.value) == f'Parameter error in {config_file}: "colour" is not in the metadata'
    assert str(UnknownParamError("colour")) == 'Parameter error: "colour" is not in the metadata'


def test_takes_the_keys_of_a_dictionary_for_the_values_allowed():
    """
    Given a parameter whose authorized values are the keys of a dictionary,
    which gives each the name an application shows for it
    When a configuration is checked
    Then the keys are the values it may take, and the error tells them
    without their names. The library took such a dictionary without saying
    so: an application relied on it.
    """
    config = JsonFlexConfig({
        "language": {"type": str, "values": {"en": "English", "fr": "Français"}}})

    config.load_config({"language": "fr"})
    with pytest.raises(UnauthorizedValueError) as refusal:
        config.set_value("language", "de")

    assert "'en', 'fr'" in str(refusal.value)
    assert "English" not in str(refusal.value)


def test_keeps_its_rules_when_the_metadata_are_changed_afterwards():
    """The metadata are read once, when the configuration is built: only
    the default values were kept from a change made afterwards."""
    metadata = {"columns": {"type": int, "max": 12},
                "language": {"type": str, "values": ["en", "fr"]}}
    config = JsonFlexConfig(metadata)
    config.load_config({})

    metadata["columns"]["max"] = 100
    metadata["language"]["values"].append("de")
    del metadata["language"]

    with pytest.raises(ValueOutOfRangeError):
        config.set_value("columns", 50)
    with pytest.raises(UnauthorizedValueError):
        config.set_value("language", "de")


def test_tells_an_unknown_parameter_as_an_error_of_the_program():
    """Asking for a parameter the metadata do not hold is a slip in the
    code: caught with the errors of a configuration, it was shown to the
    user as an error of their file."""
    assert not issubclass(UnknownParamError, ConfigError)


@pytest.mark.parametrize("use", [
    lambda config: config.get_value("name"),
    lambda config: config.set_value("name", "other"),
    lambda config: config.unset_value("columns"),
    lambda config: config.get_config(),
    lambda config: config.save("config.json"),
], ids=["get_value", "set_value", "unset_value", "get_config", "save"])
def test_refuses_plainly_to_be_used_before_a_configuration_is_loaded(use, tmp_path, monkeypatch):
    """It failed on an attribute the object did not have yet."""
    monkeypatch.chdir(tmp_path)

    with pytest.raises(RuntimeError, match="loaded"):
        use(JsonFlexConfig(METADATA))

    assert not (tmp_path / "config.json").exists()


def test_writes_as_they_are_the_letters_ascii_does_not_have(config_file):
    """They were written as escape sequences, which nobody reads by hand."""
    config = JsonFlexConfig(METADATA)
    config.load_file(config_file)
    config.set_value("name", "Été à Āž")

    config.save()

    assert '"Été à Āž"' in config_file.read_text(encoding="utf-8")
    config.load_file(config_file)
    assert config.get_value("name") == "Été à Āž"


def test_leaves_the_file_as_it_was_when_it_cannot_be_replaced(config_file, monkeypatch):
    """
    Given a configuration loaded from a file, with a value changed
    When saving fails once the new text is written, before it takes the
    place of the file
    Then the file holds what it held, and nothing is left beside it
    """
    config = JsonFlexConfig(METADATA)
    config.load_file(config_file)
    before = config_file.read_bytes()
    config.set_value("columns", 5)

    def failing_replace(*args, **kwargs):
        raise PermissionError("the file is held by another program")

    monkeypatch.setattr(os, "replace", failing_replace)
    with pytest.raises(PermissionError):
        config.save()

    assert config_file.read_bytes() == before
    assert [file.name for file in config_file.parent.iterdir()] == [config_file.name]


def test_saves_to_the_file_a_link_leads_to_and_leaves_the_link(tmp_path, config_file):
    link = tmp_path / "link.json"
    try:
        link.symlink_to(config_file)
    except OSError:
        pytest.skip("this system does not let the test make a symbolic link")
    config = JsonFlexConfig(METADATA)
    config.load_file(link)
    config.set_value("columns", 5)

    config.save()

    assert link.is_symlink()
    assert json.loads(config_file.read_text(encoding="utf-8"))["columns"] == 5


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such rights on a file")
def test_keeps_the_rights_of_the_file_it_saves_to(config_file):
    config_file.chmod(0o640)
    config = JsonFlexConfig(METADATA)
    config.load_file(config_file)
    config.set_value("columns", 5)

    config.save()

    assert config_file.stat().st_mode & 0o777 == 0o640


# --- What the errors say, word for word: an application shows them to its user ---


@pytest.mark.parametrize("config, words", [
    ({}, 'Parameter error: missing mandatory "name"'),
    (configuration(colour="blue"), 'Parameter error: unknown name "colour"'),
    (configuration(window={}), 'Parameter error: missing mandatory "width" in "window"'),
    (configuration(window={"width": 100, "height": 1}),
     'Parameter error: unknown name "height" in "window"'),
    (configuration(views=[{"name": "Seen"}]),
     'Parameter error: missing mandatory "kind" in "views[0]"'),
    (configuration(columns="6"), 'Type error on "columns": wrong value ("6", expecting int)'),
    (configuration(code=None), 'Type error on "code": wrong value (null, expecting str)'),
    (configuration(window={"width": "wide"}),
     'Type error on "width" in "window": wrong value ("wide", expecting int)'),
    (configuration(columns=0),
     'Value error on "columns": wrong value ("0", expecting greater or equal to 1)'),
    (configuration(columns=13),
     'Value error on "columns": wrong value ("13", expecting lower or equal to 12)'),
    (configuration(window={"width": 50}),
     'Value error on "width" in "window": wrong value ("50", expecting greater or equal to 100)'),
    (configuration(language="de"),
     'Value error on "language": wrong value ("de", expecting one of [\'en\', \'fr\'])'),
    (configuration(views=[{"name": "Seen", "kind": "list"}]),
     'Value error on "kind" in "views[0]": wrong value ("list", expecting one of '
     "('smart', 'playlist'))"),
    (configuration(nickname="admin"),
     'Value error on "nickname": "admin" in list of forbidden values'),
    (configuration(name="a"), 'Size error on "name": 1 below min size of 2'),
    (configuration(name="eleven char"), 'Size error on "name": 11 over max size of 10'),
    (configuration(color=[1, 2]), 'Size error on "color": 2 not equal to 3'),
    (configuration(code="abc"), 'RegEx error on "code": does not match ^[A-Z]{3}$'),
])
def test_tells_each_error_in_its_words(config, words):
    with pytest.raises(ConfigError) as refusal:
        JsonFlexConfig(METADATA).load_config(config)

    assert str(refusal.value) == words


def test_tells_what_holds_a_text_that_does_not_match_its_pattern():
    metadata = {"window": {"type": dict, "params": {"code": {"type": str, "regex": "[A-Z]+"}}}}

    with pytest.raises(RegexMismatchError) as refusal:
        JsonFlexConfig(metadata).load_config({"window": {"code": "abc"}})

    assert str(refusal.value) == 'RegEx error on "code" in "window": does not match [A-Z]+'


def test_cuts_short_a_long_configuration_that_is_not_an_object():
    with pytest.raises(NotAnObjectError) as refusal:
        JsonFlexConfig(METADATA).load_text(json.dumps(list(range(100))))

    message = str(refusal.value)
    assert "[0, 1, 2" in message and "..." in message
    assert "99" not in message


# --- Each rule, for every type it is for ---


@pytest.mark.parametrize("rules, followed, broken", [
    ({"type": int, "values": [1, 2]}, 2, 3),
    ({"type": int, "values": (1, 2)}, 2, 3),
    ({"type": int, "values": {1, 2}}, 2, 3),
    ({"type": int, "values": frozenset({1, 2})}, 2, 3),
    ({"type": int, "values": {1: "One", 2: "Two"}}, 2, 3),
    ({"type": str, "values": {"en": "English"}}, "en", "English"),
    ({"type": float, "values": [0.5, 1]}, 1, 0.25),
    ({"type": bool, "values": [True]}, True, False),
    ({"type": list, "values": [[1, 2], []]}, [], [1]),
    ({"type": list, "values": [[1, 2], []]}, [1, 2], [2, 1]),
    ({"type": list, "values": [[1, 2]]}, [1, 2], [1, "2"]),
    ({"type": list, "values": [[1, [2]]]}, [1, [2]], [1, {"2": 2}]),
    ({"type": dict, "values": [{"a": [1]}]}, {"a": [1]}, {"a": "1"}),
    ({"type": dict, "values": [{"a": 1}]}, {"a": 1}, {"b": 1}),
    ({"type": dict, "values": [{"a": 1, "b": [2]}]}, {"b": [2], "a": 1}, {"a": 1}),
    ({"type": str, "values": []}, None, "any"),
    ({"type": int, "forbidden_values": [0]}, 1, 0),
    ({"type": float, "forbidden_values": [0]}, 0.5, 0),
    ({"type": bool, "forbidden_values": [False]}, True, False),
    ({"type": str, "forbidden_values": ("", " ")}, "a", " "),
    ({"type": list, "forbidden_values": [[]]}, [1], []),
    ({"type": dict, "forbidden_values": [{}]}, {"a": 1}, {}),
    ({"type": int, "min": 3}, 3, 2),
    ({"type": int, "max": 3}, 3, 4),
    ({"type": int, "min": 3, "max": 3}, 3, 4),
    ({"type": float, "min": 0.5}, 0.5, 0.25),
    ({"type": float, "max": 1}, 1, 1.5),
    ({"type": float, "min": -math.inf, "max": 0}, -1e300, 1e-300),
    ({"type": str, "size": 2}, "ab", "abc"),
    ({"type": str, "size": 0}, "", "a"),
    ({"type": str, "min_size": 1}, "a", ""),
    ({"type": str, "max_size": 0}, "", "a"),
    ({"type": list, "size": 0}, [], [1]),
    ({"type": list, "min_size": 1}, [None], []),
    ({"type": list, "max_size": 1}, [], [1, 2]),
    ({"type": str, "regex": ""}, "", "a"),
    ({"type": str, "regex": "a|ab"}, "ab", "abc"),
    ({"type": str, "regex": "(?i)[a-z]+"}, "Ab", "a1"),
    ({"type": str, "regex": "a.b"}, "a b", "a\nb"),
])
def test_applies_each_rule_to_every_type_it_is_for(rules, followed, broken):
    """Each rule with a value that follows it and one that breaks it, at
    its limit where it has one. A value that is refused leaves the
    configuration as it was."""
    config = JsonFlexConfig({"param": rules})
    held = {} if followed is None else {"param": followed}
    config.load_config(held)

    with pytest.raises(ConfigError):
        config.set_value("param", broken)

    assert config.get_config() == held


# --- Weak cases found when the tests were taken stock of, for version 1.1 ---


@pytest.mark.parametrize("metadata, written", [
    ({"ratio": {"type": float}}, '{"ratio": 1%s}' % ("0" * 400)),
    ({"ratios": {"type": list, "items": float}}, '{"ratios": [0.5, 1%s]}' % ("0" * 400)),
    ({"window": {"type": dict, "params": {"zoom": {"type": float, "max": 4}}}},
     '{"window": {"zoom": 1%s}}' % ("0" * 400)),
])
def test_refuses_a_whole_number_too_large_to_stand_for_a_decimal(metadata, written):
    """
    Given a file where a decimal setting is written as a whole number that
    no decimal of Python holds
    When it is loaded
    Then it is refused as a value that is not a decimal. It failed on an
    `OverflowError`, which is no error of the configuration: nothing told
    the file nor the setting.
    """
    with pytest.raises(BadValueTypeError, match="expecting float"):
        JsonFlexConfig(metadata).load_text(written)


@pytest.mark.parametrize("rules, value", [
    ({"type": list, "values": [[1, 2]]}, [True, 2]),
    ({"type": list, "values": [[0, "a"]]}, [False, "a"]),
    ({"type": list, "values": [[True]]}, [1]),
    ({"type": list, "values": [[[1]]]}, [[True]]),
    ({"type": list, "values": [[1.0]]}, [True]),
    ({"type": dict, "values": [{"a": 1}]}, {"a": True}),
    ({"type": dict, "values": [{"a": {"b": [0]}}]}, {"a": {"b": [False]}}),
])
def test_takes_no_boolean_for_a_number_in_a_value_that_is_allowed(rules, value):
    """
    Given a list or a dictionary that may only be one of a few
    When it holds a boolean where an allowed one holds 1 or 0, or the
    other way round
    Then it is refused: a boolean is not a number, in what a value holds
    as in the value. Python finds `True` equal to 1, and the value passed.
    """
    with pytest.raises(UnauthorizedValueError):
        JsonFlexConfig({"param": rules}).load_config({"param": value})


@pytest.mark.parametrize("rules, value", [
    ({"type": list, "forbidden_values": [[1, 2]]}, [True, 2]),
    ({"type": dict, "forbidden_values": [{"a": 1}]}, {"a": True}),
    ({"type": dict, "forbidden_values": [{"a": [False]}]}, {"a": [0]}),
])
def test_takes_no_boolean_for_a_number_in_a_value_that_is_forbidden(rules, value):
    JsonFlexConfig({"param": rules}).load_config({"param": value})


@pytest.mark.parametrize("rules, value", [
    ({"type": list, "values": [[1, 2]]}, [1.0, 2]),
    ({"type": list, "values": [[0.5, [1.0]]]}, [0.5, [1]]),
    ({"type": dict, "values": [{"a": 1}]}, {"a": 1.0}),
])
def test_takes_a_whole_number_for_the_decimal_it_stands_for_in_a_value_that_is_allowed(
        rules, value):
    """A file tells a number, whole or decimal: the two are the same
    number in what a value holds, as they are in the value."""
    JsonFlexConfig({"param": rules}).load_config({"param": value})


@pytest.mark.parametrize("rules", [
    {"type": list, "values": [[1]], "forbidden_values": [[1.0]]},
    {"type": dict, "values": [{"a": [1]}], "forbidden_values": [{"a": [1]}]},
])
def test_refuses_a_list_or_a_dictionary_both_allowed_and_forbidden(rules):
    with pytest.raises(MetadataError):
        JsonFlexConfig({"param": rules})


def test_accepts_a_list_allowed_that_differs_by_a_boolean_from_a_forbidden_one():
    JsonFlexConfig({"param": {"type": list, "values": [[1]], "forbidden_values": [[True]]}})


def test_names_the_file_that_is_not_written_in_utf_8(tmp_path):
    """
    Given a settings file saved in another encoding than UTF-8, by an old
    editor
    When it is loaded
    Then the error is one of the configuration, and names the file. It
    failed on a `UnicodeDecodeError`, which named no file.
    """
    path = tmp_path / "config.json"
    path.write_bytes('{"name": "é"}'.encode("latin-1"))

    with pytest.raises(BadJsonError, match="config.json"):
        JsonFlexConfig(METADATA).load_file(path)


@pytest.mark.parametrize("depth", [100, 300, 500, 700, 900, 1500])
def test_tells_values_held_too_deep_as_an_error_of_the_configuration(depth):
    """
    Given a text whose lists hold one another, deeper and deeper
    When it is loaded
    Then it is either loaded, and can be read, or refused as a text that
    is not JSON. Between the depth Python follows when it copies and the
    one its JSON reader follows, it failed on a `RecursionError`.
    """
    written = '{"name": "library", "notes": ' + "[" * depth + "]" * depth + "}"
    config = JsonFlexConfig(METADATA)

    try:
        config.load_text(written)
    except ConfigError as error:
        assert isinstance(error, BadJsonError)
    else:
        assert config.get_config()["name"] == NAME
        assert len(config.get_value("notes")) == 1


def test_tells_which_values_are_allowed_when_none_is():
    """An empty list of allowed values was told as a list of forbidden
    ones."""
    config = JsonFlexConfig({"theme": {"type": str, "values": []}})

    with pytest.raises(UnauthorizedValueError) as refusal:
        config.load_config({"theme": "night"})

    assert str(refusal.value) == (
        'Value error on "theme": wrong value ("night", expecting one of [])')


@pytest.mark.parametrize("given", [
    {1, 2}, types.MappingProxyType({"name": NAME}), object(), ("name", NAME), NAME, 3, None,
], ids=["set", "mapping_that_is_no_dict", "object", "tuple", "text", "number", "nothing"])
def test_refuses_plainly_what_is_given_for_a_configuration_and_is_no_dictionary(given):
    """What is given may be anything: what JSON does not hold failed on a
    `TypeError` while the error was being written, or while it was copied."""
    config = loaded()

    with pytest.raises(NotAnObjectError, match="JSON object"):
        config.load_config(given)

    assert config.get_config() == configuration()


@pytest.mark.parametrize("values, shown", [
    ({"columns": "four\nfive"}, "four\\nfive"),
    ({"language": "en\r\n"}, "en\\r\\n"),
    ({"nickname\u2028": "guest"}, "nickname\\u2028"),
    ({"window": {"width": 100, "depth\x0b": 1}}, "depth\\x0b"),
    ({"folders": ["a\x85b", 3]}, "folders"),
    ({"views": [{"name": "All", "kind": "first\x1cline"}]}, "first\\x1cline"),
])
def test_tells_each_error_on_one_line_whatever_the_configuration_holds(values, shown):
    """
    Given a configuration where a value, or a name, holds a line break
    When it is refused, with other errors
    Then each error keeps to its line: the break is told as it is written
    in a text. The errors of a configuration are told one per line, and a
    value that broke the line made two errors of one.
    """
    with pytest.raises(ConfigErrorGroup) as refusal:
        loaded(colour="blue", **values)

    message = str(refusal.value)
    assert message.splitlines() == [str(error) for error in refusal.value.errors]
    assert len(refusal.value.errors) == 2
    assert shown in message


def test_keeps_its_default_values_when_what_it_gave_is_changed():
    """A default value is read as a copy, down to what it holds: changed
    in place, it was the default of the next reading."""
    config = JsonFlexConfig({"window": {"type": dict, "default": {"size": [1]}},
                             "rows": {"type": list, "default": [[1]]}})
    config.load_config({})

    config.get_value("window")["size"].append(2)
    config.get_value("rows")[0].append(2)

    assert config.get_value("window") == {"size": [1]}
    assert config.get_value("rows") == [[1]]


# --- What is written is read back as it was given: JSON, and nothing else ---


# Parameters whose rules look at nothing of what they hold
UNCHECKED = {
    "list": {"type": list},
    "dict": {"type": dict},
    "count": {"type": int},
    "level": {"type": int, "max": 9},
}
TOO_LONG_TO_WRITE = 10 ** 5000


@pytest.mark.parametrize("param, value", [
    ("list", [{1, 2}]), ("list", [frozenset()]), ("list", [object()]), ("list", [b"ab"]),
    ("list", [bytearray(b"ab")]), ("list", [1j]), ("list", [range(3)]), ("list", [json]),
    ("list", [(1, 2)]), ("list", [[1, [2, (3,)]]]), ("list", [{"a": (1,)}]),
    ("list", [{1: "a"}]), ("list", [{1.5: "a"}]), ("list", [{True: "a"}]),
    ("list", [{None: "a"}]), ("list", [{("a", "b"): 1}]), ("list", [[{"a": {2: 1}}]]),
    ("list", [types.MappingProxyType({})]), ("list", [type("Text", (str,), {})("a")]),
    ("list", [type("Whole", (int,), {})(1)]), ("list", [type("Rows", (list,), {})()]),
    ("list", [type("Keys", (dict,), {})()]),
    ("dict", {"a": {1, 2}}), ("dict", {"a": (1, 2)}), ("dict", {1: "a"}), ("dict", {None: 1}),
    ("dict", {"a": {"b": [object()]}}), ("dict", {"a": {2: 1}}),
    pytest.param("list", [TOO_LONG_TO_WRITE], id="too_long_in_a_list"),
    pytest.param("dict", {"a": TOO_LONG_TO_WRITE}, id="too_long_in_a_dictionary"),
    pytest.param("count", TOO_LONG_TO_WRITE, id="too_long"),
    pytest.param("count", -TOO_LONG_TO_WRITE, id="too_long_and_negative"),
    pytest.param("level", TOO_LONG_TO_WRITE, id="too_long_over_a_bound"),
    pytest.param("level", -TOO_LONG_TO_WRITE, id="too_long_under_a_bound"),
])
def test_refuses_what_a_json_file_does_not_hold(param, value):
    """
    Given a value that was not read from JSON, where the rules of its
    parameter look at nothing: what a list or a dictionary without rules
    holds
    When it holds what JSON does not (a set, a tuple, bytes, an object, a
    key that is no text, a whole number longer than Python writes)
    Then it is refused. It was kept, and either could not be saved, or was
    read back from the file as another value than the one given.
    """
    config = JsonFlexConfig(UNCHECKED)
    config.load_config({"list": [1], "dict": {"a": 1}})
    held = repr(config.get_config())

    with pytest.raises(ConfigError):
        config.set_value(param, value)
    with pytest.raises(ConfigError):
        JsonFlexConfig(UNCHECKED).load_config({param: value})

    assert repr(config.get_config()) == held


@pytest.mark.parametrize("param, value, words", [
    ("list", [1, {2}], 'Type error on "list": wrong value ("{2}", expecting a value of JSON)'),
    ("dict", {"a": {1: 2}},
     'Type error on "dict": wrong value ("1", expecting a text for every key)'),
    pytest.param(
        "count", TOO_LONG_TO_WRITE,
        'Type error on "count": wrong value ("a whole number too long to be told", expecting '
        "a whole number Python can write)", id="too_long"),
    pytest.param(
        "level", TOO_LONG_TO_WRITE,
        'Value error on "level": wrong value ("a whole number too long to be told", expecting '
        "lower or equal to 9)", id="too_long_over_a_bound"),
])
def test_tells_what_is_not_json_in_the_words_of_the_other_errors(param, value, words):
    with pytest.raises(ConfigError) as refusal:
        JsonFlexConfig(UNCHECKED).load_config({param: value})

    assert str(refusal.value) == words
    assert (refusal.value.param, refusal.value.context) == (param, "")


JSON_WHERE_NOTHING_IS_CHECKED = {
    "list": [None, True, 0, -1.5, "", "é", [], {}, [None, [None]], {"": None, "a": [1, {"b": 2.0}]},
             10 ** 30, 1e300, -0.0],
    "dict": {"": None, "nothing": None, "a": {"b": {"c": [None, False]}}, "é": 1.0},
}


def test_keeps_every_value_of_json_where_nothing_is_checked(tmp_path):
    """
    Given a list and a dictionary without rules, which hold every kind of
    value JSON has, null among them: in a list whose places have a meaning,
    null tells a place that is given no value
    When they are loaded, saved, and loaded again
    Then they are read back as they were given, types included.
    """
    path = tmp_path / "config.json"
    config = JsonFlexConfig(UNCHECKED)

    config.load_config(JSON_WHERE_NOTHING_IS_CHECKED)
    config.save(path)
    again = JsonFlexConfig(UNCHECKED)
    again.load_file(path)

    assert repr(again.get_config()) == repr(JSON_WHERE_NOTHING_IS_CHECKED)
    assert repr(config.get_config()) == repr(JSON_WHERE_NOTHING_IS_CHECKED)


# --- A file is read in one way only ---


@pytest.mark.parametrize("written, key", [
    ('{"name": "first", "name": "library"}', "name"),
    ('{"name": "library", "columns": 4, "name": "library"}', "name"),
    ('{"name": "library", "window": {"width": 100, "width": 200}}', "width"),
    ('{"name": "library", "views": [{"name": "a", "kind": "smart", "kind": "playlist"}]}',
     "kind"),
    ('{"name": "library", "notes": [[{"a": 1, "b": 2, "a": 1}]]}', "a"),
    ('{"name": "library", "notes": [{"a": 1, "\\u0061": 2}]}', "a"),
    ('{"name": "library", "colour": 1, "colour": 2}', "colour"),
    ('{"name": "library", "notes": [{"": 1, "": 2}]}', ""),
])
def test_refuses_a_text_where_a_key_is_written_twice(written, key):
    """
    Given a file written by hand where the same setting is written twice,
    at any depth, with the same value or not
    When it is loaded
    Then it is refused, and the key is told: nothing says which of the two
    values was meant. The last one was taken, without a word.
    """
    config = loaded()

    with pytest.raises(BadJsonError) as refusal:
        config.load_text(written)

    assert f'"{key}" is written twice' in str(refusal.value)
    assert config.get_config() == configuration()


def test_names_the_file_where_a_key_is_written_twice(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"name": "library", "columns": 4, "columns": 6}', encoding="utf-8")

    with pytest.raises(BadJsonError, match="config.json.*columns"):
        JsonFlexConfig(METADATA).load_file(path)


def test_accepts_the_same_key_in_two_dictionaries():
    config = loaded(views=[VIEW, VIEW], window={"width": 100, "title": "width"},
                    notes=[{"name": 1}, {"name": 2}, {"notes": {"notes": 3}}])

    assert config.get_value("views") == [VIEW, VIEW]


# --- Found by a second reading of version 1.1 ---


def test_refuses_rules_that_hold_themselves():
    """
    Given rules that hold themselves, as those of a tree written by giving
    a dictionary to itself
    When the configuration is built
    Then the error is one of the metadata: the rules are read once, down to
    their end. It failed on a `RecursionError`.
    """
    items = {"type": list}
    items["items"] = items
    params = {"type": dict, "params": {}}
    params["params"]["inside"] = params
    cases = {"cases": {"leaf": {"type": int}, "branch": {"type": list}}}
    cases["cases"]["branch"]["items"] = cases

    for rules in (items, params, cases):
        with pytest.raises(MetadataError, match="hold themselves"):
            JsonFlexConfig({"tree": rules})


def held_in_itself(kind):
    """A list, or a dictionary, that holds itself: what no file holds."""
    if kind is list:
        value = [1]
        value.append(value)
    else:
        value = {"a": 1}
        value["itself"] = value
    return value


@pytest.mark.parametrize("param, kind", [("list", list), ("list", dict), ("dict", dict)])
def test_refuses_a_value_that_holds_itself(param, kind):
    """
    Given a list or a dictionary that holds itself, which a program can
    make and no file can hold
    When it is given as a value, or in a configuration
    Then it is refused as an error of the configuration, which is kept as
    it was: it failed on a `RecursionError`.
    """
    config = JsonFlexConfig(UNCHECKED)
    config.load_config({"list": [1], "dict": {"a": 1}})
    held = repr(config.get_config())
    value = held_in_itself(kind)
    if param == "list" and kind is dict:
        value = [value]

    with pytest.raises(ConfigError) as given_alone:
        config.set_value(param, value)
    with pytest.raises(ConfigError) as given_in_a_configuration:
        config.load_config({param: value})

    assert given_alone.value.param == param
    assert "too deep" in str(given_alone.value)
    assert "too deep" in str(given_in_a_configuration.value)
    assert repr(config.get_config()) == held


def test_refuses_a_default_value_that_holds_itself():
    with pytest.raises(MetadataError, match="(?s)Wrong default value.*too deep"):
        JsonFlexConfig({"rows": {"type": list, "default": held_in_itself(list)}})


def test_refuses_a_default_value_that_is_not_json():
    for default in ([{1, 2}], [json], [(1, 2)], [{1: "a"}]):
        with pytest.raises(MetadataError, match="Wrong default value"):
            JsonFlexConfig({"rows": {"type": list, "default": default}})


def test_takes_a_dictionary_of_another_kind_for_a_configuration_and_keeps_a_plain_one():
    """What is given for a configuration is any dictionary of Python, as
    before: the one kept is plain, and not the one given."""
    import collections

    given = collections.OrderedDict(name=NAME, notes=[1])
    config = JsonFlexConfig(METADATA)

    config.load_config(given)
    given["notes"].append(2)

    assert type(config.get_config()) is dict
    assert config.get_config() == configuration(notes=[1])


# --- A text that cannot be written ---


HALF_A_CHARACTER = "\ud83d"


@pytest.mark.parametrize("written", [
    '{"name": "library", "nickname": "\\ud83d"}',
    '{"name": "lib\\ud83drary"}',
    '{"name": "library", "notes": ["a", ["\\udc00"]]}',
    '{"name": "library", "notes": [{"\\ud83d": 1}]}',
    '{"name": "library", "folders": ["\\ud83d"]}',
    '{"name": "library", "window": {"width": 100, "title": "\\ud83d"}}',
])
def test_refuses_a_text_that_holds_half_a_character(written):
    """
    Given a file where a character written as two codes, an emoji for
    one, was cut in two: half of it is left
    When it is loaded
    Then it is refused, as an error of the configuration that keeps to
    its line and can itself be written. Python reads half a character and
    cannot write it: the file was loaded, and could never be saved again.
    """
    config = loaded()

    with pytest.raises(ConfigError) as refusal:
        config.load_text(written)

    message = str(refusal.value)
    assert message.encode("utf-8") and len(message.splitlines()) == 1
    assert "\\ud83d" in message or "\\udc00" in message
    assert config.get_config() == configuration()


@pytest.mark.parametrize("param, value", [
    ("code", HALF_A_CHARACTER), ("notes", [HALF_A_CHARACTER]),
    ("notes", [{HALF_A_CHARACTER: 1}]), ("notes", [{"a": [HALF_A_CHARACTER * 2]}]),
])
def test_refuses_to_be_given_a_text_that_holds_half_a_character(param, value):
    config = loaded()

    with pytest.raises(ConfigError):
        config.set_value(param, value)

    assert config.get_config() == configuration()


def test_tells_in_a_text_that_can_be_written_a_name_that_holds_half_a_character():
    with pytest.raises(BadNameError) as refusal:
        JsonFlexConfig(METADATA).load_config(configuration(**{"colo" + HALF_A_CHARACTER: 1}))

    assert str(refusal.value) == 'Parameter error: unknown name "colo\\ud83d"'


def test_keeps_a_whole_character_written_as_two_codes(tmp_path):
    """Both halves make the character: it is read, saved as it is, and
    read back."""
    path = tmp_path / "config.json"
    config = JsonFlexConfig(METADATA)
    config.load_text('{"name": "library", "notes": ["\\ud83d\\ude00"]}')

    config.save(path)
    again = JsonFlexConfig(METADATA)
    again.load_file(path)

    assert again.get_value("notes") == ["\U0001f600"]


# --- What is read is taken back ---


def test_takes_back_what_it_gave_for_a_parameter_that_has_no_value():
    """
    Given a parameter that has no value and no default one, which is read
    as `None`
    When what was read is given back
    Then it is taken, and the parameter stays without a value: whatever is
    read can be given back. `None` was refused as a value of no type.
    """
    config = loaded(columns=4)

    config.set_value("code", config.get_value("code"))

    assert config.get_value("code") is None
    assert config.get_config() == configuration(columns=4)


def test_leaves_without_a_value_a_parameter_that_is_given_none():
    """`None` is no value when it is given as when it is read: the
    parameter is left out, and its default value is read if it has one."""
    config = loaded(columns=4, code="ABC")

    config.set_value("code", None)
    config.set_value("columns", None)

    assert config.get_value("code") is None
    assert config.get_value("columns") == DEFAULT_COLUMNS
    assert config.get_config() == configuration()


def test_gives_back_its_value_to_a_parameter_given_none_when_changes_are_discarded():
    config = loaded(code="ABC")

    config.set_value("code", None)
    config.discard_changes()

    assert config.get_value("code") == "ABC"


def test_refuses_none_for_a_mandatory_parameter_and_inside_a_value():
    """A mandatory parameter is not left without a value, and `None` is no
    value inside one that has rules."""
    config = loaded(window={"width": 100})

    with pytest.raises(MissingMandatoryError):
        config.set_value("name", None)
    with pytest.raises(BadValueTypeError):
        config.set_value("window", {"width": None})
    with pytest.raises(BadValueTypeError):
        config.set_value("folders", ["a", None])
    with pytest.raises(UnknownParamError):
        config.set_value("colour", None)

    assert config.get_config() == configuration(window={"width": 100})


@pytest.mark.parametrize("values", [
    {}, {"columns": 4, "language": "fr", "folders": ["a"], "color": [1, 2, 3], "ratio": 1,
         "views": [VIEW], "window": {"width": 100, "title": "Main"}, "notes": [None, [1]],
         "enabled": False, "code": "ABC"},
])
def test_reads_the_same_values_once_each_was_given_back(values):
    """
    Given a configuration, some of whose parameters have a value, some a
    default value, some none
    When each value read is given back as it was read
    Then none is refused, and every value is read as before. A default
    value that was given back is a value of the configuration from then on.
    """
    config = loaded(**values)
    read = {param: config.get_value(param) for param in METADATA}

    for param, value in read.items():
        config.set_value(param, value)

    assert repr({param: config.get_value(param) for param in METADATA}) == repr(read)
