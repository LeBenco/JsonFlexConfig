"""Tests of the validation of a configuration against its metadata
(`JsonFlexConfig`): types, bounds, mandatory parameters, sizes, lists and
nested parameters, then reading, changing and saving values.

The metadata is a small one written here; the files are temporary.
"""
import json

import pytest

import json_flex_config

from json_flex_config import (BadNameException, BadSequenceSizeException, BadValueTypeException,
                            ConfigException, InexistentParamException, JsonFlexConfig,
                            MissingMandatoryException, RegexMismatchException,
                            UnauthorizedValueException, ValueOutOfRangeException)

DEFAULT_LANGUAGE = "en"
DEFAULT_COLUMNS = 6
LABEL = "Name of the library"



def numbers_checked_apart(param, value, param_path):
    """A rule of its own: it takes a number where the other rules ask for a
    text, and refuses a negative one."""
    if not isinstance(value, int):
        return False
    if value < 0:
        raise ValueOutOfRangeException(param, value, 0, param_path)
    return True


METADATA = {
    "name": {"type": str, "mandatory": True, "minsize": 2, "maxsize": 10, "label": LABEL},
    "language": {"type": str, "default": DEFAULT_LANGUAGE, "values": ["en", "fr"]},
    "code": {"type": str, "regex": r"^[A-Z]{3}$"},
    "reference": {"type": str, "regex": r"^[A-Z]{3}$", "check": numbers_checked_apart},
    "nickname": {"type": str, "forbidden_values": ["admin"]},
    "columns": {"type": int, "min": 1, "max": 12, "default": DEFAULT_COLUMNS},
    "ratio": {"type": float, "min": 0, "max": 1},
    "enabled": {"type": bool},
    "folders": {"type": list, "content": str, "minsize": 1, "maxsize": 3},
    "color": {"type": list, "content": int, "size": 3},
    "views": {"type": list, "content": {"type": dict, "content": {
        "name": {"type": str, "mandatory": True},
        "kind": {"type": str, "mandatory": True, "values": ("smart", "playlist")},
        "rows": {"type": int, "min": 1},
    }}},
    "window": {"type": dict, "content": {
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
    config.LoadJson(json.dumps(configuration(**values)))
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
    {"language": None, "window": None},
])
def test_accepts_a_configuration_that_follows_its_metadata(values):
    """Bounds and sizes are accepted at their limits; a parameter that is
    not mandatory may be left out, or be null."""
    JsonFlexConfig(METADATA).SetConfig(configuration(**values))


# --- A configuration that is refused ---


@pytest.mark.parametrize("config, error", [
    ({}, MissingMandatoryException),
    ({"name": None}, MissingMandatoryException),
    (configuration(colour="blue"), BadNameException),
])
def test_refuses_a_missing_mandatory_parameter_and_an_unknown_one(config, error):
    with pytest.raises(error):
        JsonFlexConfig(METADATA).SetConfig(config)


@pytest.mark.parametrize("values", [
    {"name": 3}, {"columns": "6"}, {"columns": 6.0}, {"columns": True},
    {"enabled": 1}, {"enabled": "true"}, {"ratio": "half"}, {"ratio": True},
    {"folders": "a"}, {"window": [100]}, {"views": {"name": "Seen"}},
])
def test_refuses_a_value_of_another_type(values):
    """The type is the exact one: a boolean is not taken for a number, nor
    a number for a boolean."""
    with pytest.raises(BadValueTypeException):
        JsonFlexConfig(METADATA).SetConfig(configuration(**values))


def test_takes_a_whole_number_for_a_decimal_one():
    """
    Given a settings file written by hand, where a decimal setting is
    written as a whole number (« 1 » for « 1.0 »)
    When it is loaded
    Then the setting is read as the decimal it stands for: it was refused,
    and the whole file with it.
    """
    config = JsonFlexConfig(METADATA)

    config.LoadJson(json.dumps(configuration(ratio=1)))

    assert config.GetParamValue("ratio") == 1.0
    assert type(config.GetParamValue("ratio")) is float


@pytest.mark.parametrize("values", [{"folders": ["a", 2]}, {"color": [10, "20", 30]}])
def test_refuses_a_list_that_holds_an_item_of_another_type(values):
    with pytest.raises(BadValueTypeException):
        JsonFlexConfig(METADATA).SetConfig(configuration(**values))


@pytest.mark.parametrize("values", [
    {"columns": 0}, {"columns": 13}, {"ratio": -0.1}, {"ratio": 1.5},
])
def test_refuses_a_number_out_of_its_bounds(values):
    with pytest.raises(ValueOutOfRangeException):
        JsonFlexConfig(METADATA).SetConfig(configuration(**values))


@pytest.mark.parametrize("values", [
    {"name": "a"}, {"name": "eleven char"},
    {"folders": []}, {"folders": ["a", "b", "c", "d"]},
    {"color": [10, 20]}, {"color": [10, 20, 30, 40]},
])
def test_refuses_a_text_or_a_list_of_the_wrong_size(values):
    with pytest.raises(BadSequenceSizeException):
        JsonFlexConfig(METADATA).SetConfig(configuration(**values))


@pytest.mark.parametrize("values", [{"language": "de"}, {"nickname": "admin"}])
def test_refuses_a_value_that_is_not_allowed_or_is_forbidden(values):
    with pytest.raises(UnauthorizedValueException):
        JsonFlexConfig(METADATA).SetConfig(configuration(**values))


@pytest.mark.parametrize("code", ["abc", "AB", "ABCD"])
def test_refuses_a_text_that_does_not_match_its_pattern(code):
    with pytest.raises(RegexMismatchException):
        JsonFlexConfig(METADATA).SetConfig(configuration(code=code))


# --- Parameters inside a parameter: a dictionary, a list of dictionaries ---


@pytest.mark.parametrize("values, error", [
    ({"window": {}}, MissingMandatoryException),
    ({"window": {"width": None}}, MissingMandatoryException),
    ({"window": {"width": 800, "height": 600}}, BadNameException),
    ({"window": {"width": "800"}}, BadValueTypeException),
    ({"window": {"width": 50}}, ValueOutOfRangeException),
    ({"views": [{"name": "Seen"}]}, MissingMandatoryException),
    ({"views": [VIEW, {"name": "To see", "kind": "list"}]}, UnauthorizedValueException),
    ({"views": [dict(VIEW, icon="star")]}, BadNameException),
    ({"views": [dict(VIEW, rows="2")]}, BadValueTypeException),
    ({"views": [dict(VIEW, rows=0)]}, ValueOutOfRangeException),
])
def test_applies_the_rules_of_the_parameters_inside_a_parameter(values, error):
    with pytest.raises(error):
        JsonFlexConfig(METADATA).SetConfig(configuration(**values))


def test_names_the_parameter_and_where_it_is_when_it_refuses_it():
    with pytest.raises(ConfigException) as refusal:
        JsonFlexConfig(METADATA).SetConfig(configuration(window={"width": "800"}))

    assert "width" in str(refusal.value)
    assert "window" in str(refusal.value)


@pytest.mark.parametrize("values, error", [
    ({"columns": "6"}, BadValueTypeException),
    ({"ratio": 1.5}, ValueOutOfRangeException),
])
def test_quotes_once_the_name_and_the_value_it_refuses(values, error):
    """The name was written between two pairs of quotes in some messages,
    and the value opened a quote it did not close in others."""
    (param, value), = values.items()

    with pytest.raises(error) as refusal:
        JsonFlexConfig(METADATA).SetConfig(configuration(**values))

    message = str(refusal.value)
    assert f'"{param}"' in message and '""' not in message
    assert f'"{value}"' in message


# --- A parameter that has a rule of its own ---


def test_accepts_a_value_the_rule_of_its_parameter_checked_itself():
    """The other rules would refuse it: they are not applied to a value the
    rule of the parameter took charge of."""
    assert loaded(reference=12).GetParamValue("reference") == 12


def test_refuses_a_value_the_rule_of_its_parameter_refuses():
    with pytest.raises(ValueOutOfRangeException):
        JsonFlexConfig(METADATA).SetConfig(configuration(reference=-1))


@pytest.mark.parametrize("reference, error", [("abc", RegexMismatchException),
                                              (1.5, BadValueTypeException)])
def test_applies_the_other_rules_to_a_value_the_rule_of_its_parameter_leaves_to_them(
        reference, error):
    JsonFlexConfig(METADATA).SetConfig(configuration(reference="ABC"))
    with pytest.raises(error):
        JsonFlexConfig(METADATA).SetConfig(configuration(reference=reference))


# --- Reading values ---


def test_returns_the_value_the_configuration_gives():
    assert loaded(columns=4).GetParamValue("columns") == 4


def test_returns_the_default_value_of_a_parameter_that_is_left_out():
    config = loaded()

    assert config.GetParamValue("language") == DEFAULT_LANGUAGE
    assert config.GetParamValue("columns") == DEFAULT_COLUMNS


def test_returns_nothing_for_a_parameter_left_out_that_has_no_default_value():
    assert loaded().GetParamValue("code") is None


def test_returns_a_list_as_a_tuple():
    """What is read cannot be changed in place: a value is changed by
    `SetParamValue`, which checks it."""
    assert loaded(folders=["a", "b"]).GetParamValue("folders") == ("a", "b")


def test_keeps_its_views_when_a_view_it_gave_is_changed():
    """
    Given a configuration that holds a view
    When the view it gave is changed in place, or the window it gave
    Then the configuration still holds what it held: a value is changed
    only by `SetParamValue`, which checks it. The items of the tuple were
    the dicts of the configuration, which changed with them unchecked.
    """
    config = loaded(views=[VIEW], window={"width": 800})

    config.GetParamValue("views")[0]["kind"] = "anything"
    config.GetParamValue("window")["width"] = 1

    assert config.GetParamValue("views") == (VIEW,)
    assert config.GetParamValue("window") == {"width": 800}


def test_keeps_the_views_it_was_given_when_they_are_changed_afterwards():
    """
    Given views given to the configuration
    When they are changed afterwards
    Then the configuration holds what it was given and checked: it shared
    the dicts with whoever gave them.
    """
    config = loaded()
    views = [dict(VIEW)]
    config.SetParamValue("views", views)

    views[0]["kind"] = "anything"

    assert config.GetParamValue("views") == (VIEW,)


def test_returns_the_label_of_a_parameter():
    assert loaded().GetParamLabel("name") == LABEL
    assert loaded().GetParamLabel("code") is None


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

    config.LoadFile(str(path))

    assert config.GetParamValue("columns") == 4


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

    with pytest.raises(ConfigException) as error:
        config.LoadFile(str(path))

    assert str(path) in str(error.value)
    assert "line 3" in str(error.value)


def test_writes_no_byte_order_mark_of_its_own_when_it_saves(tmp_path):
    """The mark is read, never written: a file it saves is plain
    UTF-8, whatever the file it was loaded from held."""
    path = tmp_path / "config.json"
    path.write_text(json.dumps(configuration(columns=4)), encoding="utf-8-sig")
    config = JsonFlexConfig(METADATA)
    config.LoadFile(str(path))

    config.SaveConfigToFile()

    assert not path.read_bytes().startswith(BYTE_ORDER_MARK)


def test_raises_inexistent_param_when_an_unknown_parameter_is_read(config_file):
    config = JsonFlexConfig(METADATA)
    config.LoadFile(str(config_file))

    with pytest.raises(InexistentParamException):
        config.GetParamValue("colour")
    with pytest.raises(InexistentParamException):
        config.GetParamLabel("colour")


# --- Changing and saving values ---


def test_changes_a_value(config_file):
    config = JsonFlexConfig(METADATA)
    config.LoadFile(str(config_file))

    config.SetParamValue("columns", 8)

    assert config.GetParamValue("columns") == 8


@pytest.mark.parametrize("param, value, error", [
    ("columns", 99, ValueOutOfRangeException),
    ("columns", "8", BadValueTypeException),
    ("language", "de", UnauthorizedValueException),
    ("name", None, MissingMandatoryException),
    ("colour", "blue", InexistentParamException),
])
def test_keeps_the_former_value_when_the_new_one_is_refused(config_file, param, value, error):
    config = JsonFlexConfig(METADATA)
    config.LoadFile(str(config_file))
    before = dict(config.GetConfig())

    with pytest.raises(error):
        config.SetParamValue(param, value)

    assert config.GetConfig() == before


def test_writes_nothing_to_the_file_until_it_is_saved(config_file):
    config = JsonFlexConfig(METADATA)
    config.LoadFile(str(config_file))

    config.SetParamValue("columns", 8)

    assert json.loads(config_file.read_text(encoding="utf-8"))["columns"] == 4


def test_saves_the_changed_values_to_the_file_it_was_loaded_from(config_file):
    config = JsonFlexConfig(METADATA)
    config.LoadFile(str(config_file))
    config.SetParamValue("columns", 8)

    config.SaveConfigToFile()

    assert json.loads(config_file.read_text(encoding="utf-8")) == configuration(columns=8)


def test_comes_back_to_the_values_last_saved_when_changes_are_discarded(config_file):
    config = JsonFlexConfig(METADATA)
    config.LoadFile(str(config_file))
    config.SetParamValue("columns", 8)
    config.SetParamValue("language", "fr")

    config.DiscardChanges()

    assert config.GetParamValue("columns") == 4
    assert config.GetParamValue("language") == DEFAULT_LANGUAGE


def test_keeps_the_saved_values_when_changes_are_discarded_after_saving(config_file):
    config = JsonFlexConfig(METADATA)
    config.LoadFile(str(config_file))
    config.SetParamValue("columns", 8)
    config.SaveConfigToFile()

    config.DiscardChanges()

    assert config.GetParamValue("columns") == 8


# --- Cases that used to fail with an error of another kind ---


def test_accepts_a_list_whose_items_have_no_rule():
    """« content » is optional for a list: without it, any item goes."""
    JsonFlexConfig(METADATA).SetConfig(configuration(notes=["anything", 2]))


def test_refuses_as_a_configuration_error_a_list_item_that_is_not_a_dictionary():
    with pytest.raises(BadValueTypeException):
        JsonFlexConfig(METADATA).SetConfig(configuration(views=[3]))


def test_raises_inexistent_param_when_the_configuration_was_not_loaded_from_a_file():
    with pytest.raises(InexistentParamException):
        loaded().GetParamValue("colour")


def test_raises_inexistent_param_for_the_label_of_an_unknown_parameter_without_a_file():
    with pytest.raises(InexistentParamException):
        loaded().GetParamLabel("colour")


def test_names_the_file_of_an_unknown_parameter_when_there_is_one(tmp_path):
    file = tmp_path / "config.json"
    file.write_text(json.dumps(configuration()), encoding="utf-8")
    config = JsonFlexConfig(METADATA)
    config.LoadFile(str(file))

    with pytest.raises(InexistentParamException, match="config.json"):
        config.GetParamValue("colour")


# --- What the errors say: the preferences show it to the user ---


def test_names_the_parameter_whose_value_does_not_match_its_pattern():
    with pytest.raises(RegexMismatchException) as raised:
        JsonFlexConfig(METADATA).SetConfig(configuration(code="abc"))

    assert '"code"' in str(raised.value)


def test_tells_which_values_a_parameter_may_take():
    with pytest.raises(UnauthorizedValueException) as raised:
        JsonFlexConfig(METADATA).SetConfig(configuration(language="de"))

    assert "expecting one of ['en', 'fr']" in str(raised.value)


def test_closes_the_quotes_around_what_holds_a_parameter_whose_value_is_not_allowed():
    with pytest.raises(UnauthorizedValueException) as raised:
        JsonFlexConfig(METADATA).SetConfig(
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
    config.SetConfig(configuration())

    config.SetParamValue("columns", 4)
    assert config.GetParamValue("columns") == 4
    config.DiscardChanges()

    assert config.GetParamValue("columns") == DEFAULT_COLUMNS


def test_names_the_list_and_the_place_of_an_item_it_refuses():
    """The place of an item in a list was written as the whole item, and the
    name of the list was left out."""
    with pytest.raises(MissingMandatoryException) as refusal:
        JsonFlexConfig(METADATA).SetConfig(
            configuration(views=[VIEW, {"name": "To see"}]))

    message = str(refusal.value)
    assert "views[1]" in message
    assert "To see" not in message


def test_accepts_a_list_of_dictionaries_whose_items_have_no_rule():
    """A list of dictionaries described without the rules of their keys
    raised a `KeyError`."""
    config = JsonFlexConfig({"items": {"type": list, "content": {"type": dict}}})

    config.SetConfig({"items": [{"any": 1}]})
    with pytest.raises(BadValueTypeException):
        config.SetConfig({"items": [3]})


def test_takes_whole_numbers_for_the_decimals_of_a_list():
    """A whole number is taken for a decimal one in a parameter, and was
    refused in a list of decimals."""
    config = JsonFlexConfig({"weights": {"type": list, "content": float}})

    config.LoadJson('{"weights": [1, 0.5]}')

    weights = config.GetParamValue("weights")
    assert weights == (1.0, 0.5) and type(weights[0]) is float


def test_keeps_its_values_when_the_configuration_it_gave_is_changed():
    """`GetConfig` gave the dictionary the object holds: changed in place,
    it escaped the checks and the changes could not be discarded."""
    config = loaded(columns=4)

    config.GetConfig()["columns"] = "many"

    assert config.GetParamValue("columns") == 4


def test_keeps_its_values_when_the_configuration_it_was_given_is_changed():
    """`SetConfig` kept the dictionary of the caller, and changed it: a whole
    number written for a decimal became a decimal in the caller's hands."""
    given = configuration(columns=4, ratio=1)
    config = JsonFlexConfig(METADATA)

    config.SetConfig(given)
    given["columns"] = "many"

    assert config.GetParamValue("columns") == 4
    assert type(given["ratio"]) is int


def test_refuses_plainly_to_save_a_configuration_that_has_no_file():
    """With no file given and none loaded, saving failed on `open(None)`."""
    config = JsonFlexConfig(METADATA)
    config.SetConfig(configuration())

    with pytest.raises(ValueError, match="file"):
        config.SaveConfigToFile()


def test_leaves_the_file_as_it_was_when_saving_fails(config_file, monkeypatch):
    """The file was emptied before the text to write was made: a failure
    then left an empty file, and the next start found no configuration."""
    config = JsonFlexConfig(METADATA)
    config.LoadFile(config_file)
    before = config_file.read_bytes()
    config.SetParamValue("columns", 5)

    def failing_dumps(*args, **kwargs):
        raise RuntimeError("disk full")

    monkeypatch.setattr(json_flex_config.json, "dumps", failing_dumps)
    with pytest.raises(RuntimeError):
        config.SaveConfigToFile()

    assert config_file.read_bytes() == before
