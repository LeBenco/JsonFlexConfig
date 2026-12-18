"""Tests of the rules of what a parameter holds, and of the parameters that
take several forms: the rules of the items of a list (`"items"`), those of
the values of a dictionary whose keys are free (`"items"` again), and the
cases of a parameter (`"cases"`).

They are sorted by what they protect: metadata that are wrong, a
configuration that is wrong, what is read, what is written.

The metadata is a small one written here; the files are temporary.
"""
import copy
import json

import pytest

from json_flex_config import (BadNameError, BadSequenceSizeError, BadValueTypeError,
                              CaseMismatchError, ConfigError, ConfigErrorGroup,
                              JsonFlexConfig, MetadataError, MissingMandatoryError,
                              RegexMismatchError, UnauthorizedValueError,
                              ValueOutOfRangeError)

LOWEST, HIGHEST = 0, 255
BLACK = [0, 0, 0]
LABEL = "Fill of a button"

COMPONENT = {"type": int, "min": LOWEST, "max": HIGHEST}
# A colour, and one that may have an opacity
COLOUR = {"type": list, "size": 3, "items": COMPONENT}
COLOUR_OF_A_GRADIENT = {"type": list, "min_size": 3, "max_size": 4, "items": COMPONENT}
STOP = {"type": dict, "params": {
    "position": {"type": float, "mandatory": True, "min": 0, "max": 1},
    "color": {**COLOUR_OF_A_GRADIENT, "mandatory": True},
}}
# What a gradient holds whatever its shape
OF_ANY_SHAPE = {
    "start_color": {**COLOUR_OF_A_GRADIENT, "mandatory": True},
    "end_color": {**COLOUR_OF_A_GRADIENT, "mandatory": True},
    "stops": {"type": list, "items": STOP},
    "angle": {"type": float},
}
LINEAR = {"type": dict, "params": {
    "shape": {"type": str, "mandatory": True, "values": ["linear"]},
    **OF_ANY_SHAPE,
}}
RADIAL = {"type": dict, "params": {
    "shape": {"type": str, "mandatory": True, "values": ["radial"]},
    **OF_ANY_SHAPE,
    "center": {"type": list, "size": 2, "items": float},
    "radius": {"type": float, "min": 0},
    "ratio": {"type": float, "min": 0.01, "max": 100},
}}


METADATA = {
    # A parameter that takes one of three forms, two of them dictionaries
    "fill": {"cases": {"colour": COLOUR, "linear": LINEAR, "radial": RADIAL},
             "default": BLACK, "label": LABEL, "custom": {"ui": "FillPicker"}},
    "colour": COLOUR,
    "tags": {"type": list, "items": {"type": str, "values": ["new", "seen"],
                                     "forbidden_values": ["seen "]}},
    "codes": {"type": list, "max_size": 3,
              "items": {"type": str, "regex": "[A-Z]{3}", "label": "Code of a country"}},
    "names": {"type": list, "items": {"type": str, "min_size": 2, "max_size": 4,
                                      "forbidden_values": ["root"]}},
    "ratios": {"type": list, "items": {"type": float, "min": 0, "max": 1}},
    "flags": {"type": list, "items": {"type": bool, "values": [True]}},
    "numbers": {"type": list, "items": {"type": int, "max": 9}},
    # A list of lists
    "grid": {"type": list, "items": {"type": list, "size": 2, "items": float}},
    "palette": {"type": list, "items": COLOUR},
    "views": {"type": list, "items": {"type": dict, "params": {
        "name": {"type": str, "mandatory": True},
        "columns": {"type": list, "items": {"type": str, "values": ["title", "year"]}},
    }}},
    # Dictionaries whose keys are free
    "sizes": {"type": dict, "items": {"type": int, "min": 0}},
    "weights": {"type": dict, "items": float},
    "palettes": {"type": dict, "items": {"type": list, "items": COLOUR}},
    "profiles": {"type": dict, "items": {"type": dict, "params": {
        "name": {"type": str, "mandatory": True},
        "age": {"type": int, "min": 0},
    }}},
    # Cases of different types, and cases of the same type
    "width": {"cases": {"pixels": {"type": int, "min": 0},
                        "keyword": {"type": str, "values": ["auto", "fill"]}}},
    "whole_first": {"cases": {"whole": {"type": int}, "decimal": {"type": float}}},
    "decimal_first": {"cases": {"decimal": {"type": float}, "whole": {"type": int}}},
    "port": {"cases": {"low": {"type": int, "min": 0, "max": 1023},
                       "high": {"type": int, "min": 49152, "max": 65535}}},
    "amount": {"cases": {"number": {"type": int, "min": 0},
                         "list": {"type": list, "items": int}}},
    # Cases at every depth
    "mixed": {"type": list, "items": {"cases": {"number": {"type": float},
                                                "word": {"type": str, "min_size": 1}}}},
    "limits": {"type": dict, "items": {"cases": {"number": {"type": int, "min": 0},
                                                 "none": {"type": str, "values": ["none"]}}}},
    "window": {"type": dict, "params": {
        "size": {"cases": {"pixels": {"type": int, "min": 100},
                           "keyword": {"type": str, "values": ["full"]}},
                 "mandatory": True, "label": "Size of the window"},
        "background": {"cases": {"colour": COLOUR, "linear": LINEAR, "radial": RADIAL}},
    }},
}

LINEAR_GRADIENT = {"shape": "linear", "angle": 90, "start_color": [38, 44, 53],
                   "end_color": [29, 33, 39]}
RADIAL_GRADIENT = {"shape": "radial", "center": [0.5, 0], "radius": 1, "ratio": 2,
                   "start_color": [62, 101, 135, 200], "end_color": [48, 65, 87],
                   "stops": [{"position": 0, "color": [55, 80, 110]},
                             {"position": 0.5, "color": [50, 70, 100, 255]}]}
# A configuration that gives a value to every parameter, in every form
EVERYTHING = {
    "fill": RADIAL_GRADIENT, "colour": [1, 2, 3], "tags": ["new", "seen"],
    "codes": ["FRA", "USA"], "names": ["ab", "abcd"], "ratios": [0, 0.5, 1],
    "flags": [True], "numbers": [1, 9], "grid": [[0, 1], [0.5, 2]],
    "palette": [[0, 0, 0], [255, 255, 255]],
    "views": [{"name": "All", "columns": ["title", "year"]}, {"name": "Seen"}],
    "sizes": {"small": 0, "large": 12}, "weights": {"a": 1, "b": 0.5},
    "palettes": {"night": [[0, 0, 0]], "empty": []},
    "profiles": {"first": {"name": "Ann", "age": 3}, "second": {"name": "Bob"}},
    "width": "auto", "whole_first": 1, "decimal_first": 1, "port": 50000,
    "amount": 0, "mixed": [1, "one", 0.5], "limits": {"low": 0, "high": "none"},
    "window": {"size": "full", "background": LINEAR_GRADIENT},
}


def loaded(**values):
    config = JsonFlexConfig(METADATA)
    config.load_text(json.dumps(values))
    return config


def refusal_of(values):
    """The error a configuration is refused with."""
    with pytest.raises(ConfigError) as refusal:
        JsonFlexConfig(METADATA).load_config(values)
    return refusal.value


def told(error):
    """What an error tells apart from its message."""
    return type(error), error.param, error.context


# --- Metadata that are wrong: the rules of what a parameter holds ---


@pytest.mark.parametrize("rules, place", [
    pytest.param({"type": list, "items": {"min": 0}}, "param[]", id="items_without_a_type"),
    pytest.param({"type": list, "items": {}}, "param[]", id="items_without_any_rule"),
    pytest.param({"type": list, "items": {"type": int, "mandatory": True}}, "param[]",
                 id="mandatory_item"),
    pytest.param({"type": list, "items": {"type": int, "mandatory": False}}, "param[]",
                 id="item_that_is_not_mandatory"),
    pytest.param({"type": list, "items": {"type": int, "default": 0}}, "param[]",
                 id="default_item"),
    pytest.param({"type": list, "items": {"type": int, "regex": r"\d"}}, "param[]",
                 id="pattern_for_whole_items"),
    pytest.param({"type": list, "items": {"type": str, "min": 0}}, "param[]",
                 id="bound_for_items_that_are_texts"),
    pytest.param({"type": list, "items": {"type": bool, "size": 1}}, "param[]",
                 id="size_for_items_that_are_booleans"),
    pytest.param({"type": list, "items": {"type": int, "params": {}}}, "param[]",
                 id="params_for_whole_items"),
    pytest.param({"type": list, "items": {"type": int, "items": int}}, "param[]",
                 id="items_for_whole_items"),
    pytest.param({"type": list, "items": {"type": int, "minimum": 0}}, "param[]",
                 id="unknown_rule_of_items"),
    pytest.param({"type": list, "items": {"type": int, "min": 9, "max": 0}}, "param[]",
                 id="bounds_of_items_the_wrong_way_round"),
    pytest.param({"type": list, "items": {"type": str, "size": 2, "max_size": 3}}, "param[]",
                 id="size_of_items_with_a_bound_of_size"),
    pytest.param({"type": list, "items": {"type": str, "regex": "[A-"}}, "param[]",
                 id="pattern_of_items_that_cannot_be_read"),
    pytest.param({"type": list, "items": {"type": str, "values": ["a", 1]}}, "param[]",
                 id="value_of_items_of_another_type"),
    pytest.param({"type": list, "items": {"type": str, "values": ["a"],
                                          "forbidden_values": ["a"]}}, "param[]",
                 id="value_of_items_both_allowed_and_forbidden"),
    pytest.param({"type": list, "items": {"type": int, "check": print}}, "param[]",
                 id="rule_of_its_own_the_library_no_longer_has_for_items"),
    pytest.param({"type": list, "items": {"type": int, "custom": "Spin"}}, "param[]",
                 id="custom_of_items_that_is_not_a_dictionary"),
    pytest.param({"type": list, "items": {"type": tuple}}, "param[]",
                 id="items_of_a_type_json_does_not_have"),
    pytest.param({"type": list, "items": [int]}, "param", id="items_given_as_a_list"),
    pytest.param({"type": list, "items": None}, "param", id="items_that_are_null"),
    pytest.param({"type": list, "items": {"type": list, "items": {"type": int, "min": "0"}}},
                 "param[][]", id="wrong_rule_in_a_list_of_lists"),
    pytest.param({"type": list, "items": {"type": list, "items": {"type": list, "items": str,
                                                                  "size": -1}}},
                 "param[][]", id="wrong_rule_two_lists_down"),
    pytest.param({"type": list, "items": {"type": dict, "params": {
        "rows": {"type": list, "items": {"type": int, "mandatory": True}}}}},
        "param[].rows[]", id="mandatory_item_inside_the_items_of_a_list"),
    pytest.param({"type": dict, "items": {"min": 0}}, "param{}",
                 id="values_of_a_dictionary_without_a_type"),
    pytest.param({"type": dict, "items": {"type": int, "mandatory": True}}, "param{}",
                 id="mandatory_value_of_a_dictionary"),
    pytest.param({"type": dict, "items": {"type": int, "default": 0}}, "param{}",
                 id="default_value_of_a_dictionary"),
    pytest.param({"type": dict, "items": {"type": int, "size": 2}}, "param{}",
                 id="size_for_whole_values_of_a_dictionary"),
    pytest.param({"type": dict, "items": "int"}, "param",
                 id="values_of_a_dictionary_of_a_type_given_by_its_name"),
    pytest.param({"type": dict, "items": {"type": dict, "items": {"type": str, "max": 1}}},
                 "param{}{}", id="wrong_rule_in_a_dictionary_of_dictionaries"),
    pytest.param({"type": dict, "items": {"type": list, "items": {"type": int, "max": "9"}}},
                 "param{}[]", id="wrong_rule_in_a_dictionary_of_lists"),
    pytest.param({"type": dict, "items": int, "params": {"width": {"type": int}}}, "param",
                 id="dictionary_with_free_keys_and_named_ones"),
    pytest.param({"type": dict, "items": int, "params": {}}, "param",
                 id="dictionary_with_free_keys_and_no_named_one"),
    pytest.param({"type": str, "items": {"type": str}}, "param", id="items_for_a_text"),
    pytest.param({"type": int, "items": int}, "param", id="items_for_a_number"),
])
def test_refuses_rules_of_items_that_could_not_be_applied_as_they_read(rules, place):
    """
    Given the rules of what a list or a dictionary holds, written wrong: a
    rule they do not take (an item has no name, so it is neither mandatory
    nor given a default value), a rule that is not for their type, an
    unknown one, or two that no value can follow together
    When the configuration is built
    Then the error is told at once, as one of the program, and names the
    place of the wrong rule.
    """
    with pytest.raises(MetadataError) as refusal:
        JsonFlexConfig({"param": rules})

    assert not isinstance(refusal.value, ConfigError)
    assert f'"{place}"' in str(refusal.value)


# --- Metadata that are wrong: the cases of a parameter ---


TWO_CASES = {"number": {"type": int}, "word": {"type": str}}


@pytest.mark.parametrize("rules, place", [
    pytest.param({"cases": [{"type": int}, {"type": str}]}, "param", id="cases_given_as_a_list"),
    pytest.param({"cases": "number"}, "param", id="cases_given_as_a_text"),
    pytest.param({"cases": None}, "param", id="cases_that_are_null"),
    pytest.param({"cases": {}}, "param", id="no_case"),
    pytest.param({"cases": {"number": {"type": int}}}, "param", id="one_case"),
    pytest.param({"cases": {1: {"type": int}, "word": {"type": str}}}, "param",
                 id="case_whose_name_is_not_a_text"),
    pytest.param({"cases": {"": {"type": int}, "word": {"type": str}}}, "param",
                 id="case_without_a_name"),
    pytest.param({"cases": {"number": int, "word": str}}, "param(number)",
                 id="cases_given_as_types"),
    pytest.param({"cases": {"number": {"type": int}, "word": {}}}, "param(word)",
                 id="case_without_a_type"),
    pytest.param({"cases": {"number": {"type": int}, "word": {"type": "str"}}}, "param(word)",
                 id="case_of_a_type_given_by_its_name"),
    pytest.param({"cases": {"number": {"type": int}, "other": {"cases": TWO_CASES}}},
                 "param(other)", id="cases_inside_a_case"),
    pytest.param({"cases": {"number": {"type": int, "default": 0}, "word": {"type": str}}},
                 "param(number)", id="default_of_a_case"),
    pytest.param({"cases": {"number": {"type": int, "mandatory": True}, "word": {"type": str}}},
                 "param(number)", id="mandatory_case"),
    pytest.param({"cases": {"number": {"type": int, "mandatory": False}, "word": {"type": str}}},
                 "param(number)", id="case_that_is_not_mandatory"),
    pytest.param({"cases": {"number": {"type": int, "label": "Number"}, "word": {"type": str}}},
                 "param(number)", id="label_of_a_case"),
    pytest.param({"cases": {"number": {"type": int, "custom": "Spin"}, "word": {"type": str}}},
                 "param(number)", id="custom_of_a_case_that_is_not_a_dictionary"),
    pytest.param({"cases": {"number": {"type": int, "regex": "1"}, "word": {"type": str}}},
                 "param(number)", id="rule_that_is_not_for_the_type_of_its_case"),
    pytest.param({"cases": {"number": {"type": int, "maxi": 9}, "word": {"type": str}}},
                 "param(number)", id="unknown_rule_of_a_case"),
    pytest.param({"cases": {"number": {"type": int, "min": 9, "max": 1}, "word": {"type": str}}},
                 "param(number)", id="bounds_of_a_case_the_wrong_way_round"),
    pytest.param({"cases": {"number": {"type": int}, "form": {"type": dict, "params": {
        "width": {"type": int, "minimum": 0}}}}}, "param(form).width",
        id="wrong_rule_inside_a_case"),
    pytest.param({"cases": {"number": {"type": int}, "form": {"type": dict, "params": {
        "width": {"type": int, "default": 0}}}}}, "param(form).width",
        id="default_inside_a_case"),
    pytest.param({"cases": {"number": {"type": int}, "rows": {"type": list, "items": {
        "type": int, "mandatory": True}}}}, "param(rows)[]", id="mandatory_item_of_a_case"),
    pytest.param({"cases": TWO_CASES, "type": int}, "param", id="cases_and_a_type"),
    pytest.param({"cases": TWO_CASES, "min": 0}, "param", id="cases_and_a_bound"),
    pytest.param({"cases": TWO_CASES, "size": 2}, "param", id="cases_and_a_size"),
    pytest.param({"cases": TWO_CASES, "regex": "a"}, "param", id="cases_and_a_pattern"),
    pytest.param({"cases": TWO_CASES, "values": [1, "a"]}, "param", id="cases_and_values"),
    pytest.param({"cases": TWO_CASES, "forbidden_values": [1]}, "param",
                 id="cases_and_forbidden_values"),
    pytest.param({"cases": TWO_CASES, "items": int}, "param", id="cases_and_items"),
    pytest.param({"cases": TWO_CASES, "params": {}}, "param", id="cases_and_params"),
    pytest.param({"cases": TWO_CASES, "check": print}, "param",
                 id="cases_and_a_rule_the_library_no_longer_has"),
    pytest.param({"cases": {"number": {"type": int, "check": print}, "word": {"type": str}}},
                 "param(number)", id="case_with_a_rule_the_library_no_longer_has"),
    pytest.param({"cases": TWO_CASES, "kind": "any"}, "param", id="cases_and_an_unknown_rule"),
    pytest.param({"cases": TWO_CASES, "mandatory": "yes"}, "param",
                 id="cases_and_a_mandatory_that_is_not_a_boolean"),
    pytest.param({"cases": TWO_CASES, "custom": "Select"}, "param",
                 id="cases_and_a_custom_that_is_not_a_dictionary"),
    pytest.param({"cases": TWO_CASES, "mandatory": True, "default": 1}, "param",
                 id="cases_mandatory_with_a_default"),
    pytest.param({"cases": TWO_CASES, "default": 1.5}, "param",
                 id="default_of_the_type_of_no_case"),
    pytest.param({"cases": TWO_CASES, "default": None}, "param", id="default_that_is_null"),
    pytest.param({"cases": {"low": {"type": int, "max": 3}, "high": {"type": int, "min": 7}},
                  "default": 5}, "param", id="default_that_follows_no_case"),
    pytest.param({"type": list, "items": {"cases": TWO_CASES, "mandatory": True}}, "param[]",
                 id="mandatory_items_that_have_cases"),
    pytest.param({"type": list, "items": {"cases": TWO_CASES, "default": 1}}, "param[]",
                 id="default_items_that_have_cases"),
    pytest.param({"type": list, "items": {"cases": {"number": {"type": int}}}}, "param[]",
                 id="one_case_for_items"),
    pytest.param({"type": list, "items": {"cases": {"number": {"type": int, "min": "0"},
                                                    "word": {"type": str}}}},
                 "param[](number)", id="wrong_rule_of_a_case_of_items"),
    pytest.param({"type": dict, "items": {"cases": {"number": {"type": int},
                                                    "word": {"type": str, "max": 1}}}},
                 "param{}(word)", id="wrong_rule_of_a_case_of_the_values_of_a_dictionary"),
    pytest.param({"type": dict, "params": {"size": {"cases": TWO_CASES, "default": 1}}},
                 "param.size", id="default_of_cases_inside_a_dictionary"),
    pytest.param({"type": dict, "params": {"size": {"cases": {"number": {"type": int}}}}},
                 "param.size", id="one_case_inside_a_dictionary"),
])
def test_refuses_cases_that_could_not_be_applied_as_they_read(rules, place):
    """
    Given cases written wrong: fewer than two (one case is written as the
    rules of the parameter), a case without a name or without a type, a
    case that holds what belongs to the parameter (its default value, its
    label, whether it is mandatory), a rule of a value written beside the
    cases, or a default value that follows none
    When the configuration is built
    Then the error is told at once, as one of the program, and names the
    place of what is wrong: a parameter is written in one way only.
    """
    with pytest.raises(MetadataError) as refusal:
        JsonFlexConfig({"param": rules})

    assert not isinstance(refusal.value, ConfigError)
    assert f'"{place}"' in str(refusal.value)


def test_tells_the_default_value_that_follows_none_of_its_cases():
    metadata = {"port": {"cases": {"low": {"type": int, "max": 3},
                                   "high": {"type": int, "min": 7}}, "default": 5}}

    with pytest.raises(MetadataError, match="(?s)Wrong default value.*port.*low.*high"):
        JsonFlexConfig(metadata)


# --- Metadata that are right ---


@pytest.mark.parametrize("rules, value", [
    pytest.param({"type": list, "items": int}, [1, 2], id="items_of_a_type"),
    pytest.param({"type": list, "items": {"type": int}}, [1, 2],
                 id="items_of_a_type_written_as_rules"),
    pytest.param({"type": list, "items": {"type": int, "label": "Row", "custom": {"ui": "Spin"}}},
                 [1], id="items_with_a_label_and_what_the_application_adds"),
    pytest.param({"type": list, "items": {"type": float, "min": 0, "max": float("inf")}},
                 [1e300], id="items_with_an_infinite_bound"),
    pytest.param({"type": list, "items": {"type": float, "values": [0, 1]}}, [1, 0.0],
                 id="whole_numbers_allowed_for_decimal_items"),
    pytest.param({"type": list, "items": {"type": str, "values": {"a": "First", "b": "Second"}}},
                 ["a", "b"], id="values_of_items_given_names"),
    pytest.param({"type": list, "items": {"type": list}}, [[1, "a", [2]]],
                 id="lists_whose_items_have_no_rule"),
    pytest.param({"type": list, "items": {"type": dict, "items": int}}, [{"a": 1}, {}],
                 id="list_of_dictionaries_with_free_keys"),
    pytest.param({"type": dict, "items": int}, {"a": 1, "": 2}, id="values_of_a_type"),
    pytest.param({"type": dict, "items": {"type": dict}}, {"a": {"any": [1]}},
                 id="dictionaries_whose_values_have_no_rule"),
    pytest.param({"type": dict, "items": {"type": dict, "items": {"type": dict, "items": bool}}},
                 {"a": {"b": {"c": True}}}, id="dictionaries_three_deep"),
    pytest.param({"type": dict, "params": {"items": {"type": int}, "cases": {"type": str},
                                           "params": {"type": bool}}},
                 {"items": 1, "cases": "any", "params": True},
                 id="parameters_named_as_rules"),
    pytest.param({"type": dict, "items": {"type": int}}, {"items": 1, "cases": 2, "type": 3},
                 id="free_keys_named_as_rules"),
    pytest.param({"cases": {"cases": {"type": int}, "type": {"type": str}}}, "any",
                 id="cases_named_as_rules"),
    pytest.param({"cases": {"a": {"type": int}, "b": {"type": int}}}, 1,
                 id="two_cases_that_take_the_same_values"),
    pytest.param({"cases": TWO_CASES, "mandatory": True}, "a", id="mandatory_cases"),
    pytest.param({"cases": {"number": {"type": int, "custom": {"ui": "Spin"}},
                            "word": {"type": str, "custom": {}}}, "custom": {"ui": "Stack"}},
                 1, id="cases_with_what_the_application_adds_to_each"),
    pytest.param({"cases": TWO_CASES, "mandatory": False, "default": "a"}, 1,
                 id="cases_with_a_default"),
    pytest.param({"cases": {"list": {"type": list, "items": {"cases": TWO_CASES}},
                            "word": {"type": str}}}, [1, "a"],
                 id="cases_inside_the_items_of_a_case"),
    pytest.param({"cases": {"form": {"type": dict, "params": {"size": {"cases": TWO_CASES}}},
                            "word": {"type": str}}}, {"size": 1},
                 id="cases_inside_the_parameters_of_a_case"),
])
def test_accepts_rules_of_items_and_cases_that_are_unusual_and_right(rules, value):
    """A word of the rules names a parameter, a free key or a case as well
    as any other: it is a rule only where a rule is expected."""
    JsonFlexConfig({"param": rules}).load_config({"param": value})


def test_accepts_metadata_that_use_the_same_rules_in_several_places():
    """The rules of a colour are written once and given to every parameter
    that holds one: the metadata are read, never changed."""
    before = copy.deepcopy(METADATA)

    JsonFlexConfig(METADATA).load_config(copy.deepcopy(EVERYTHING))

    assert METADATA == before


def test_keeps_its_rules_of_items_and_cases_when_the_metadata_are_changed_afterwards():
    metadata = {"levels": {"type": list, "items": {"type": int, "max": 9}},
                "width": {"cases": {"pixels": {"type": int, "max": 9},
                                    "keyword": {"type": str, "values": ["auto"]}}}}
    config = JsonFlexConfig(metadata)

    metadata["levels"]["items"]["max"] = 99
    metadata["width"]["cases"]["pixels"]["max"] = 99
    metadata["width"]["cases"]["keyword"]["values"].append("fill")
    del metadata["width"]["cases"]["keyword"]

    for values in ({"levels": [10]}, {"width": 10}, {"width": "fill"}):
        with pytest.raises(ConfigError):
            config.load_config(values)
    config.load_config({"levels": [9], "width": "auto"})


# --- A configuration that is right ---


def test_accepts_a_configuration_that_gives_every_parameter_a_value():
    JsonFlexConfig(METADATA).load_config(EVERYTHING)


@pytest.mark.parametrize("values", [
    {}, {"colour": [LOWEST, HIGHEST, 12]}, {"tags": []}, {"codes": ["FRA", "USA", "ITA"]},
    {"names": ["ab", "abcd"]}, {"ratios": [0, 1, 0.0, 1.0]}, {"flags": []}, {"flags": [True, True]},
    {"numbers": [0, 9, 8]}, {"grid": []}, {"grid": [[0, 0]]}, {"palette": []},
    {"views": [{"name": "All", "columns": []}]},
    {"sizes": {}}, {"sizes": {"": 0}}, {"sizes": {"a b": 1, "é": 2, "0": 3}},
    {"weights": {"a": 0}}, {"palettes": {"a": [], "b": [[1, 2, 3], [4, 5, 6]]}},
    {"profiles": {}}, {"profiles": {"a": {"name": "Ann", "age": 0}}},
    {"fill": [LOWEST, HIGHEST, 0]}, {"fill": LINEAR_GRADIENT}, {"fill": RADIAL_GRADIENT},
    {"fill": {"shape": "linear", "start_color": BLACK, "end_color": BLACK}},
    {"fill": {"shape": "radial", "start_color": BLACK, "end_color": BLACK, "ratio": 0.01}},
    {"fill": {"shape": "radial", "start_color": BLACK, "end_color": BLACK, "ratio": 100,
              "radius": 0, "stops": []}},
    {"width": 0}, {"width": "auto"}, {"width": "fill"},
    {"whole_first": 1}, {"whole_first": 1.5}, {"decimal_first": 1}, {"decimal_first": 1.5},
    {"port": 0}, {"port": 1023}, {"port": 49152}, {"port": 65535},
    {"amount": 0}, {"amount": []}, {"amount": [1, 2]},
    {"mixed": []}, {"mixed": ["a", 1, 0.5, "b"]},
    {"limits": {"a": 0, "b": "none"}},
    {"window": {"size": 100}}, {"window": {"size": "full", "background": BLACK}},
    {"window": {"size": 100, "background": RADIAL_GRADIENT}},
])
def test_accepts_what_follows_the_rules_of_its_items_or_one_of_its_cases(values):
    """Bounds and sizes are accepted at their limits, an empty list or
    dictionary has no item to refuse, and a key may be any text."""
    JsonFlexConfig(METADATA).load_config(values)


# --- A configuration that is wrong: the items of a list ---


@pytest.mark.parametrize("values, error, param", [
    ({"colour": [0, -1, 0]}, ValueOutOfRangeError, "colour[1]"),
    ({"colour": [0, 0, 256]}, ValueOutOfRangeError, "colour[2]"),
    ({"colour": [300, 0, 0]}, ValueOutOfRangeError, "colour[0]"),
    ({"colour": [0, "0", 0]}, BadValueTypeError, "colour[1]"),
    ({"colour": [0, 0.0, 0]}, BadValueTypeError, "colour[1]"),
    ({"colour": [True, 0, 0]}, BadValueTypeError, "colour[0]"),
    ({"colour": [0, 0, None]}, BadValueTypeError, "colour[2]"),
    ({"colour": [0, 0, [0]]}, BadValueTypeError, "colour[2]"),
    ({"tags": ["new", "old"]}, UnauthorizedValueError, "tags[1]"),
    ({"tags": ["seen "]}, UnauthorizedValueError, "tags[0]"),
    ({"tags": [1]}, BadValueTypeError, "tags[0]"),
    ({"codes": ["FRA", "fra"]}, RegexMismatchError, "codes[1]"),
    ({"codes": ["FRAN"]}, RegexMismatchError, "codes[0]"),
    ({"codes": [""]}, RegexMismatchError, "codes[0]"),
    ({"names": ["ab", "a"]}, BadSequenceSizeError, "names[1]"),
    ({"names": ["abcde"]}, BadSequenceSizeError, "names[0]"),
    ({"names": ["root"]}, UnauthorizedValueError, "names[0]"),
    ({"ratios": [0.5, 1.5]}, ValueOutOfRangeError, "ratios[1]"),
    ({"ratios": [-1]}, ValueOutOfRangeError, "ratios[0]"),
    ({"ratios": [True]}, BadValueTypeError, "ratios[0]"),
    ({"ratios": ["0.5"]}, BadValueTypeError, "ratios[0]"),
    ({"flags": [True, False]}, UnauthorizedValueError, "flags[1]"),
    ({"flags": [1]}, BadValueTypeError, "flags[0]"),
    ({"numbers": [10]}, ValueOutOfRangeError, "numbers[0]"),
    ({"grid": [[0, 1], [0]]}, BadSequenceSizeError, "grid[1]"),
    ({"grid": [[0, 1, 2]]}, BadSequenceSizeError, "grid[0]"),
    ({"grid": [[0, "1"]]}, BadValueTypeError, "grid[0][1]"),
    ({"grid": [[0, 1], [None, 1]]}, BadValueTypeError, "grid[1][0]"),
    ({"grid": [0]}, BadValueTypeError, "grid[0]"),
    ({"grid": [{"0": 0, "1": 1}]}, BadValueTypeError, "grid[0]"),
    ({"palette": [[0, 0, 0], [0, 256, 0]]}, ValueOutOfRangeError, "palette[1][1]"),
    ({"palette": [[0, 0]]}, BadSequenceSizeError, "palette[0]"),
    ({"views": [3]}, BadValueTypeError, "views[0]"),
    ({"views": [{"name": "All"}, None]}, BadValueTypeError, "views[1]"),
])
def test_names_the_place_of_the_item_of_a_list_it_refuses(values, error, param):
    """
    Given a list whose items have rules: a type, bounds, a size, a
    pattern, values allowed or forbidden
    When an item breaks one, at any depth of lists
    Then the error is the one of that rule and names the place of the item
    in its list. The list alone was named, and only the type was checked.
    """
    assert told(refusal_of(values)) == (error, param, "")


@pytest.mark.parametrize("values, error, param, context", [
    ({"views": [{"name": "All", "columns": ["title", "rank"]}]},
     UnauthorizedValueError, "columns[1]", "views[0]"),
    ({"views": [{"name": "All"}, {"name": "Seen", "columns": [None]}]},
     BadValueTypeError, "columns[0]", "views[1]"),
    ({"views": [{"name": "All"}, {"columns": []}]}, MissingMandatoryError, "name", "views[1]"),
    ({"views": [{"name": "All", "rows": 2}]}, BadNameError, "rows", "views[0]"),
    ({"palettes": {"night": [[0, 0, 0], [0, 0, 300]]}},
     ValueOutOfRangeError, "night[1][2]", "palettes"),
    ({"window": {"size": 100, "background": [0, 0, 300]}},
     ValueOutOfRangeError, "background[2]", "window"),
])
def test_names_what_holds_the_list_of_the_item_it_refuses(values, error, param, context):
    assert told(refusal_of(values)) == (error, param, context)


def test_tells_the_first_item_of_a_list_that_breaks_a_rule():
    """One error for a list, as for any parameter: the first rule it breaks.
    A long list written wrong does not fill the message."""
    error = refusal_of({"colour": [999, -1, "0"]})

    assert told(error) == (ValueOutOfRangeError, "colour[0]", "")
    assert error.errors == (error,)


def test_checks_the_size_of_a_list_before_its_items():
    assert told(refusal_of({"colour": [999, 0]})) == (BadSequenceSizeError, "colour", "")


@pytest.mark.parametrize("values, words", [
    ({"colour": [0, 300, 0]}, 'Value error on "colour[1]": wrong value ("300", expecting '
                              "lower or equal to 255)"),
    ({"colour": [0, 0, None]}, 'Type error on "colour[2]": wrong value (null, expecting int)'),
    ({"grid": [[0, "1"]]}, 'Type error on "grid[0][1]": wrong value ("1", expecting float)'),
    ({"views": [{"name": "All", "columns": ["rank"]}]},
     'Value error on "columns[0]" in "views[0]": wrong value ("rank", expecting one of '
     "['title', 'year'])"),
    ({"sizes": {"small": -1}}, 'Value error on "small" in "sizes": wrong value ("-1", '
                               "expecting greater or equal to 0)"),
])
def test_tells_an_error_of_an_item_in_the_words_of_the_other_errors(values, words):
    assert str(refusal_of(values)) == words


# --- A configuration that is wrong: a dictionary whose keys are free ---


@pytest.mark.parametrize("values, error, param, context", [
    ({"sizes": {"small": -1}}, ValueOutOfRangeError, "small", "sizes"),
    ({"sizes": {"small": 1, "large": "12"}}, BadValueTypeError, "large", "sizes"),
    ({"sizes": {"small": 1.0}}, BadValueTypeError, "small", "sizes"),
    ({"sizes": {"small": True}}, BadValueTypeError, "small", "sizes"),
    ({"sizes": {"small": None}}, BadValueTypeError, "small", "sizes"),
    ({"sizes": {"": -1}}, ValueOutOfRangeError, "", "sizes"),
    ({"sizes": [1]}, BadValueTypeError, "sizes", ""),
    ({"weights": {"a": "1"}}, BadValueTypeError, "a", "weights"),
    ({"palettes": {"night": [[0, 0]]}}, BadSequenceSizeError, "night[0]", "palettes"),
    ({"palettes": {"night": [0]}}, BadValueTypeError, "night[0]", "palettes"),
    ({"palettes": {"night": 0}}, BadValueTypeError, "night", "palettes"),
    ({"profiles": {"first": {"age": 3}}}, MissingMandatoryError, "name", "profiles.first"),
    ({"profiles": {"first": {"name": "Ann", "age": -1}}},
     ValueOutOfRangeError, "age", "profiles.first"),
    ({"profiles": {"first": {"name": "Ann", "job": "?"}}}, BadNameError, "job", "profiles.first"),
    ({"profiles": {"first": 3}}, BadValueTypeError, "first", "profiles"),
    ({"limits": {"low": -1}}, ValueOutOfRangeError, "low", "limits"),
    ({"limits": {"low": "all"}}, UnauthorizedValueError, "low", "limits"),
    ({"limits": {"low": 1.5}}, BadValueTypeError, "low", "limits"),
])
def test_names_the_key_of_the_value_of_a_dictionary_it_refuses(values, error, param, context):
    """
    Given a dictionary whose keys are free and whose values have rules
    When a value breaks one
    Then the error names the key and the dictionary, as it names a
    parameter and what holds it. No rule is about the keys.
    """
    assert told(refusal_of(values)) == (error, param, context)


def test_tells_every_error_inside_the_dictionaries_a_dictionary_holds():
    """The parameters inside a dictionary each tell their error, whatever
    holds the dictionary."""
    error = refusal_of({"profiles": {"first": {"age": -1, "job": "?"}}})

    assert {told(one) for one in error.errors} == {
        (MissingMandatoryError, "name", "profiles.first"),
        (ValueOutOfRangeError, "age", "profiles.first"),
        (BadNameError, "job", "profiles.first")}


@pytest.mark.parametrize("key", [3, 1.5, True, None, ("a", "b")])
def test_refuses_a_key_that_is_not_a_text_in_a_dictionary_given_to_it(key):
    """
    Given a dictionary that was not read from JSON, where a key is not a
    text
    When it is given as the value of a dictionary whose values have rules
    Then it is refused: a file holds texts for keys, so the key would be
    written as a text and read back as another key than the one given.
    """
    config = loaded()

    with pytest.raises(BadValueTypeError) as refusal:
        config.set_value("sizes", {key: 1})

    assert (refusal.value.param, refusal.value.context) == ("sizes", "")
    assert str(refusal.value).endswith("expecting a text for every key)")
    assert config.get_value("sizes") is None


def test_tells_apart_a_key_that_is_no_text_from_a_value_that_is_wrong():
    """The key is told as what is wrong, in the dictionary: told as a
    value named by the key, it read as the error of a value that was right."""
    config = JsonFlexConfig({"window": {"type": dict, "params": {
        "names": {"type": dict, "items": str}}}})

    with pytest.raises(BadValueTypeError) as of_the_key:
        config.load_config({"window": {"names": {1: "a"}}})
    with pytest.raises(BadValueTypeError) as of_the_value:
        config.load_config({"window": {"names": {"1": 1}}})

    assert str(of_the_key.value) == (
        'Type error on "names" in "window": wrong value ("1", expecting a text for every key)')
    assert str(of_the_value.value) == (
        'Type error on "1" in "window.names": wrong value ("1", expecting str)')


def test_tells_the_first_value_of_a_dictionary_that_breaks_a_rule():
    """One error for a dictionary whose keys are free, as for a list."""
    error = refusal_of({"sizes": {"small": -1, "large": -2, "wide": "?"}})

    assert told(error) == (ValueOutOfRangeError, "small", "sizes")
    assert error.errors == (error,)


# --- A configuration that is wrong: the cases of a parameter ---


@pytest.mark.parametrize("values, expected", [
    ({"fill": "black"}, "list or dict"), ({"fill": 0}, "list or dict"),
    ({"fill": True}, "list or dict"), ({"fill": 1.5}, "list or dict"),
    ({"width": 1.5}, "int or str"), ({"width": True}, "int or str"),
    ({"width": [100]}, "int or str"), ({"width": {"pixels": 100}}, "int or str"),
    ({"port": "80"}, "int"), ({"port": 80.0}, "int"),
    ({"amount": 1.5}, "int or list"), ({"amount": {}}, "int or list"),
    ({"amount": "many"}, "int or list"), ({"amount": True}, "int or list"),
    ({"mixed": [True]}, "float or str"), ({"mixed": [[1]]}, "float or str"),
    ({"limits": {"low": 1.5}}, "int or str"),
])
def test_tells_the_types_a_value_of_the_type_of_no_case_may_have(values, expected):
    """Each type once, in the order of the cases."""
    error = refusal_of(values)

    assert type(error) is BadValueTypeError
    assert str(error).endswith(f"expecting {expected})")


@pytest.mark.parametrize("values", [{"fill": None}, {"width": None}, {"port": None}])
def test_refuses_null_for_a_parameter_that_has_cases(values):
    (param, _), = values.items()
    error = refusal_of(values)

    assert told(error) == (BadValueTypeError, param, "")
    assert "wrong value (null, expecting " in str(error)


def test_tells_the_types_of_the_cases_null_is_given_in_place_of():
    assert str(refusal_of({"width": None})) == (
        'Type error on "width": wrong value (null, expecting int or str)')


@pytest.mark.parametrize("values, error, param, context", [
    ({"fill": [0, 0, 300]}, ValueOutOfRangeError, "fill[2]", ""),
    ({"fill": [0, 0]}, BadSequenceSizeError, "fill", ""),
    ({"fill": [0, 0, 0, 255]}, BadSequenceSizeError, "fill", ""),
    ({"fill": [0, "0", 0]}, BadValueTypeError, "fill[1]", ""),
    ({"width": -1}, ValueOutOfRangeError, "width", ""),
    ({"width": "wide"}, UnauthorizedValueError, "width", ""),
    ({"width": ""}, UnauthorizedValueError, "width", ""),
    ({"amount": -2}, ValueOutOfRangeError, "amount", ""),
    ({"amount": [1, "2"]}, BadValueTypeError, "amount[1]", ""),
    ({"mixed": [1, ""]}, BadSequenceSizeError, "mixed[1]", ""),
    ({"mixed": [1, True]}, BadValueTypeError, "mixed[1]", ""),
    ({"mixed": [[1]]}, BadValueTypeError, "mixed[0]", ""),
    ({"window": {"size": 99}}, ValueOutOfRangeError, "size", "window"),
    ({"window": {"size": "half"}}, UnauthorizedValueError, "size", "window"),
    ({"window": {"size": 1.5}}, BadValueTypeError, "size", "window"),
    ({"window": {"size": 100, "background": [0, 0, -1]}},
     ValueOutOfRangeError, "background[2]", "window"),
])
def test_tells_the_error_of_the_only_case_of_the_type_of_the_value(values, error, param,
                                                                   context):
    """
    Given a parameter that has cases, and a value that follows none
    When one case only is of the type of the value
    Then the error is the one of that case, as if the parameter had no
    other: the cases of other types cannot be the one the value was
    written for.
    """
    assert told(refusal_of(values)) == (error, param, context)


def test_tells_a_missing_mandatory_parameter_that_has_cases():
    assert told(refusal_of({"window": {}})) == (MissingMandatoryError, "size", "window")


@pytest.mark.parametrize("values, param, context, cases", [
    ({"port": 8080}, "port", "", {
        "low": [(ValueOutOfRangeError, "port", "")],
        "high": [(ValueOutOfRangeError, "port", "")]}),
    ({"fill": {"shape": "conic", "start_color": BLACK, "end_color": BLACK}}, "fill", "", {
        "linear": [(UnauthorizedValueError, "shape", "fill")],
        "radial": [(UnauthorizedValueError, "shape", "fill")]}),
    ({"fill": {}}, "fill", "", {
        "linear": [(MissingMandatoryError, "shape", "fill"),
                   (MissingMandatoryError, "start_color", "fill"),
                   (MissingMandatoryError, "end_color", "fill")],
        "radial": [(MissingMandatoryError, "shape", "fill"),
                   (MissingMandatoryError, "start_color", "fill"),
                   (MissingMandatoryError, "end_color", "fill")]}),
    ({"fill": {"start_color": [0, 0, 300], "end_color": BLACK, "ratio": 2}}, "fill", "", {
        "linear": [(MissingMandatoryError, "shape", "fill"), (BadNameError, "ratio", "fill"),
                   (ValueOutOfRangeError, "start_color[2]", "fill")],
        "radial": [(MissingMandatoryError, "shape", "fill"),
                   (ValueOutOfRangeError, "start_color[2]", "fill")]}),
    ({"window": {"size": 100, "background": {"shape": 3, "start_color": BLACK}}},
     "background", "window", {
        "linear": [(MissingMandatoryError, "end_color", "window.background"),
                   (BadValueTypeError, "shape", "window.background")],
        "radial": [(MissingMandatoryError, "end_color", "window.background"),
                   (BadValueTypeError, "shape", "window.background")]}),
])
def test_tells_the_errors_of_each_case_of_the_type_of_the_value(values, param, context, cases):
    """
    Given a parameter that has several cases of the same type, and a value
    of that type that follows none
    When it is refused
    Then one error tells, under the name of each of these cases, what keeps
    the value from following it: nothing tells for sure which case the
    value was written for. The cases of other types are left out.
    """
    error = refusal_of(values)

    assert told(error) == (CaseMismatchError, param, context)
    assert list(error.cases) == list(cases)
    assert {name: sorted(map(told, errors), key=repr) for name, errors in error.cases.items()} \
        == {name: sorted(errors, key=repr) for name, errors in cases.items()}


def test_tells_the_cases_a_value_follows_none_of_on_one_line():
    """The errors of a configuration are told one per line: the one of the
    cases keeps to its line, each case under its name."""
    error = refusal_of({"port": 8080})

    assert str(error) == (
        'Case error on "port": follows none of its cases '
        '(low: Value error on "port": wrong value ("8080", expecting lower or equal to 1023); '
        'high: Value error on "port": wrong value ("8080", expecting greater or equal to '
        "49152))")


def test_tells_what_holds_a_parameter_whose_value_follows_none_of_its_cases():
    error = refusal_of({"window": {"size": 100, "background": {"shape": "conic"}}})

    message = str(error)
    assert message.startswith('Case error on "background" in "window": follows none of its cases (')
    assert "linear: " in message and "; radial: " in message
    assert "\n" not in message


def test_tells_a_value_that_follows_no_case_among_the_other_errors_of_a_configuration():
    with pytest.raises(ConfigErrorGroup) as refusal:
        JsonFlexConfig(METADATA).load_config({"port": 8080, "colour": [0, 0, 300], "none": 1})

    errors = refusal.value.errors
    assert {told(error) for error in errors} == {
        (CaseMismatchError, "port", ""), (ValueOutOfRangeError, "colour[2]", ""),
        (BadNameError, "none", "")}
    assert str(refusal.value).splitlines() == [str(error) for error in errors]


def test_tells_the_error_of_cases_as_one_error_of_the_configuration():
    error = refusal_of({"port": 8080})

    assert isinstance(error, ConfigError)
    assert error.errors == (error,)
    assert all(isinstance(one, ConfigError) for errors in error.cases.values() for one in errors)


def test_tells_every_error_of_the_parameters_inside_the_only_case_of_a_type():
    """The parameters inside a dictionary each tell their error, also when
    the dictionary is one case of its parameter."""
    metadata = {"size": {"cases": {
        "pixels": {"type": int},
        "box": {"type": dict, "params": {"width": {"type": int, "mandatory": True, "min": 0},
                                         "height": {"type": int, "min": 0}}}}}}

    with pytest.raises(ConfigErrorGroup) as refusal:
        JsonFlexConfig(metadata).load_config({"size": {"height": -1, "depth": 2}})

    assert {told(error) for error in refusal.value.errors} == {
        (MissingMandatoryError, "width", "size"), (ValueOutOfRangeError, "height", "size"),
        (BadNameError, "depth", "size")}


# --- What is read ---


def test_follows_the_first_case_a_value_follows():
    """
    Given two cases a whole number follows, one for whole numbers and one
    for decimals
    When a whole number is given
    Then it is read as the first of the two cases reads it: the order of the
    cases is the one they are tried in, so that the same file is always read
    the same way.
    """
    config = loaded(whole_first=1, decimal_first=1)

    assert type(config.get_value("whole_first")) is int
    assert type(config.get_value("decimal_first")) is float


@pytest.mark.parametrize("param, value, read", [
    ("whole_first", 1.5, float), ("decimal_first", 1.5, float),
    ("whole_first", 1.0, float), ("decimal_first", 1.0, float),
])
def test_reads_a_decimal_as_a_decimal_whatever_the_order_of_the_cases(param, value, read):
    config = loaded(**{param: value})

    assert type(config.get_value(param)) is read
    assert config.get_value(param) == value


def test_leaves_nothing_of_a_case_the_value_does_not_follow():
    """
    Given a first case that reads a whole number as a decimal, and that the
    value does not follow for another reason
    When the value follows a later case, which keeps whole numbers
    Then it is read as that later case reads it: a case that was tried and
    left changes nothing to the value.
    """
    metadata = {"box": {"cases": {
        "scaled": {"type": dict, "params": {"width": {"type": float},
                                            "unit": {"type": str, "mandatory": True}}},
        "plain": {"type": dict, "params": {"width": {"type": int}}}}}}
    config = JsonFlexConfig(metadata)

    config.load_config({"box": {"width": 3}})

    assert type(config.get_value("box")["width"]) is int


def test_reads_as_decimals_the_whole_numbers_of_the_case_the_value_follows():
    config = loaded(fill=RADIAL_GRADIENT)

    fill = config.get_value("fill")

    assert type(fill["radius"]) is float and type(fill["ratio"]) is float
    assert [type(coordinate) for coordinate in fill["center"]] == [float, float]
    assert [type(stop["position"]) for stop in fill["stops"]] == [float, float]
    assert all(type(component) is int for component in fill["start_color"])


@pytest.mark.parametrize("values, read", [
    ({"ratios": [0, 1]}, lambda config: config.get_value("ratios")),
    ({"grid": [[0, 1], [2, 3]]},
     lambda config: [number for row in config.get_value("grid") for number in row]),
    ({"weights": {"a": 1, "b": 2}}, lambda config: config.get_value("weights").values()),
    ({"mixed": [1, 2]}, lambda config: config.get_value("mixed")),
])
def test_reads_as_decimals_the_whole_numbers_held_where_decimals_are_expected(values, read):
    """At any depth of lists and of dictionaries, as in a parameter."""
    numbers = list(read(loaded(**values)))

    assert numbers and all(type(number) is float for number in numbers)


def test_keeps_whole_numbers_where_whole_numbers_are_expected():
    config = loaded(colour=[1, 2, 3], sizes={"small": 1}, mixed=["a"], port=80)

    assert all(type(component) is int for component in config.get_value("colour"))
    assert type(config.get_value("sizes")["small"]) is int
    assert type(config.get_value("port")) is int


def test_reads_the_same_value_each_time_it_is_asked():
    config = JsonFlexConfig(METADATA)
    config.load_config(copy.deepcopy(EVERYTHING))

    first = {param: config.get_value(param) for param in METADATA}
    second = {param: config.get_value(param) for param in METADATA}

    assert first == second
    assert repr(first) == repr(second)


def test_returns_a_list_as_a_list_whatever_case_it_follows():
    config = loaded(fill=[1, 2, 3], amount=[1, 2])

    assert config.get_value("fill") == [1, 2, 3]
    assert config.get_value("amount") == [1, 2]
    assert type(config.get_value("fill")) is list


def test_takes_back_every_value_it_gave():
    """What is read can be given back, whatever the parameter holds and
    whatever case it follows."""
    config = JsonFlexConfig(METADATA)
    config.load_config(copy.deepcopy(EVERYTHING))
    held = repr(config.get_config())

    for param in METADATA:
        config.set_value(param, config.get_value(param))

    assert repr(config.get_config()) == held


def test_keeps_its_values_when_what_it_gave_is_changed_at_any_depth():
    """What is read is a copy, down to the lists a list holds and to the
    dictionaries a dictionary holds: a value is changed by `set_value`
    only, which checks it."""
    config = JsonFlexConfig(METADATA)
    config.load_config(copy.deepcopy(EVERYTHING))

    config.get_value("grid")[0][0] = "anything"
    config.get_value("palettes")["night"][0][0] = 999
    config.get_value("profiles")["first"]["age"] = -1
    config.get_value("fill")["stops"][0]["color"][0] = 999
    config.get_value("window")["background"]["shape"] = "conic"
    config.get_config()["sizes"]["small"] = -1

    assert config.get_config() == loaded(**EVERYTHING).get_config()


def test_reads_the_default_value_and_the_label_of_a_parameter_that_has_cases():
    config = loaded()

    assert config.get_value("fill") == BLACK
    assert config.get_label("fill") == LABEL
    assert config.get_label("width") is None
    assert config.get_value("width") is None
    assert config.get_metadata()["fill"]["custom"] == {"ui": "FillPicker"}


def test_reads_as_a_decimal_a_default_value_written_as_a_whole_number_for_a_decimal_case():
    metadata = {"zoom": {"cases": {"factor": {"type": float, "min": 0},
                                   "keyword": {"type": str, "values": ["fit"]}}, "default": 1}}
    config = JsonFlexConfig(metadata)
    config.load_config({})

    assert type(config.get_value("zoom")) is float


def test_keeps_its_default_value_when_the_one_of_the_metadata_is_changed_afterwards():
    metadata = {"fill": {"cases": {"colour": COLOUR, "word": {"type": str}},
                         "default": [1, 2, 3]}}
    config = JsonFlexConfig(metadata)
    config.load_config({})

    metadata["fill"]["default"][0] = 999

    assert config.get_value("fill") == [1, 2, 3]


# --- What is written ---


@pytest.mark.parametrize("param, value", [
    ("colour", [0, 0, 300]), ("colour", [0, 0]), ("tags", ["old"]), ("grid", [[0, "1"]]),
    ("sizes", {"small": -1}), ("profiles", {"first": {}}), ("fill", "black"),
    ("fill", [0, 0, 300]), ("fill", {"shape": "conic"}), ("port", 8080),
    ("fill", {"shape": "radial", "start_color": BLACK, "end_color": BLACK, "ratio": 200}),
    ("mixed", [None]), ("limits", {"low": -1}), ("window", {"size": 99}),
    ("window", {"size": 100, "background": {"shape": "linear"}}),
])
def test_keeps_the_former_value_when_the_new_one_breaks_a_rule_of_items_or_follows_no_case(
        param, value):
    config = JsonFlexConfig(METADATA)
    config.load_config(copy.deepcopy(EVERYTHING))
    before = config.get_config()

    with pytest.raises(ConfigError):
        config.set_value(param, value)

    assert config.get_config() == before
    assert repr(config.get_config()) == repr(before)


def test_keeps_what_it_was_given_when_it_is_changed_afterwards_at_any_depth():
    """What is given is copied, down to the lists a list holds: the
    configuration keeps what it checked."""
    config = loaded()
    grid, fill = [[0.0, 1.0]], copy.deepcopy(RADIAL_GRADIENT)
    config.set_value("grid", grid)
    config.set_value("fill", fill)

    grid[0][0] = "anything"
    fill["stops"][0]["color"][0] = 999

    assert config.get_value("grid") == [[0.0, 1.0]]
    assert config.get_value("fill")["stops"][0]["color"] == [55, 80, 110]


def test_leaves_what_it_is_given_as_it_was_given():
    """The whole numbers given for decimals become decimals in the
    configuration, not in the hands of whoever gave them."""
    given = copy.deepcopy(EVERYTHING)
    as_given = repr(given)
    config = JsonFlexConfig(METADATA)

    config.load_config(given)
    config.set_value("fill", given["fill"])
    config.set_value("grid", given["grid"])
    config.set_value("weights", given["weights"])

    assert repr(given) == as_given


def test_reads_back_what_it_saved(tmp_path):
    """
    Given a configuration that gives every parameter a value, in every form
    When it is saved, then loaded again from its file
    Then the values and their types are the ones it held: what is written
    is read back in one way only, whole numbers and decimals included.
    """
    path = tmp_path / "config.json"
    config = JsonFlexConfig(METADATA)
    config.load_config(copy.deepcopy(EVERYTHING))
    held = config.get_config()

    config.save(path)
    again = JsonFlexConfig(METADATA)
    again.load_file(path)

    assert repr(again.get_config()) == repr(held)
    assert again.get_config() == held


def test_saves_twice_the_same_file(tmp_path):
    """Loading a file the library saved and saving it again changes
    nothing: no value is written another way the second time."""
    first, second = tmp_path / "first.json", tmp_path / "second.json"
    config = JsonFlexConfig(METADATA)
    config.load_config(copy.deepcopy(EVERYTHING))
    config.save(first)

    again = JsonFlexConfig(METADATA)
    again.load_file(first)
    again.save(second)

    assert second.read_bytes() == first.read_bytes()


def test_writes_as_a_decimal_the_whole_number_it_read_as_one(tmp_path):
    """The file tells apart a decimal from a whole number: a value read
    as a decimal is written with its point, and read back as a decimal by
    the cases that take both."""
    path = tmp_path / "config.json"
    config = loaded(decimal_first=1, whole_first=1, ratios=[1])

    config.save(path)

    written = json.loads(path.read_text(encoding="utf-8"))
    assert type(written["decimal_first"]) is float and type(written["whole_first"]) is int
    assert type(written["ratios"][0]) is float


def test_changes_then_discards_a_value_that_has_cases_and_one_that_has_items():
    config = loaded(fill=LINEAR_GRADIENT, sizes={"small": 1})

    config.set_value("fill", [1, 2, 3])
    config.set_value("sizes", {"large": 2})
    assert config.get_value("fill") == [1, 2, 3]
    assert config.get_value("sizes") == {"large": 2}
    config.discard_changes()

    assert config.get_value("fill") == LINEAR_GRADIENT | {"angle": 90.0}
    assert config.get_value("sizes") == {"small": 1}


def test_reads_the_default_value_of_a_parameter_that_has_cases_once_it_is_unset():
    config = loaded(fill=LINEAR_GRADIENT)

    config.unset_value("fill")

    assert config.get_value("fill") == BLACK
    assert "fill" not in config.get_config()


def test_leaves_to_the_application_what_it_adds_to_a_case():
    """What the application adds for itself is not read, in a case as in a
    parameter: the widget each form of a value is edited with, for one."""
    metadata = {"width": {"cases": {
        "pixels": {"type": int, "min": 0, "custom": {"ui": "Spin"}},
        "keyword": {"type": str, "values": ["auto"], "custom": {"ui": "Select"}}}}}
    config = JsonFlexConfig(metadata)

    config.load_config({"width": "auto"})
    with pytest.raises(ValueOutOfRangeError):
        config.set_value("width", -1)

    assert config.get_metadata()["width"]["cases"]["pixels"]["custom"] == {"ui": "Spin"}


# --- Found by a second reading ---


def test_leaves_nothing_of_a_case_the_value_does_not_follow_however_deep():
    """A case is tried on a copy of the whole value, down to what it
    holds: a whole number read as a decimal two dictionaries down, by a
    case that is left, was a decimal for the next case."""
    def box(number):
        return {"type": dict, "params": {
            "inner": {"type": dict, "params": {"rows": {"type": list, "items": number}}}}}

    scaled = box(float)
    scaled["params"]["unit"] = {"type": str, "mandatory": True}
    config = JsonFlexConfig({"box": {"cases": {"scaled": scaled, "plain": box(int)}}})

    config.load_config({"box": {"inner": {"rows": [3]}}})

    assert type(config.get_value("box")["inner"]["rows"][0]) is int


def test_tells_every_error_of_a_case_in_the_message_of_the_cases():
    metadata = {"form": {"cases": {
        "first": {"type": dict, "params": {"x": {"type": int, "mandatory": True},
                                           "y": {"type": int, "mandatory": True}}},
        "second": {"type": dict, "params": {"z": {"type": int, "mandatory": True}}}}}}

    with pytest.raises(CaseMismatchError) as refusal:
        JsonFlexConfig(metadata).load_config({"form": {}})

    assert str(refusal.value) == (
        'Case error on "form": follows none of its cases '
        '(first: Parameter error: missing mandatory "x" in "form" and Parameter error: '
        'missing mandatory "y" in "form"; second: Parameter error: missing mandatory "z" '
        'in "form")')
    assert all(type(errors) is tuple for errors in refusal.value.cases.values())


BOX = {"type": dict, "forbidden_values": [{"x": -1}], "params": {"x": {"type": int, "min": 0}}}


def test_tells_the_error_of_a_dictionary_with_those_of_what_it_holds_for_its_only_case():
    """A dictionary that breaks a rule of its own and holds a parameter
    that breaks one tells both, as it does without cases."""
    metadata = {"box": {"cases": {"none": {"type": str}, "box": BOX}}}

    with pytest.raises(ConfigErrorGroup) as refusal:
        JsonFlexConfig(metadata).load_config({"box": {"x": -1}})

    assert {told(error) for error in refusal.value.errors} == {
        (ValueOutOfRangeError, "x", "box"), (UnauthorizedValueError, "box", "")}


def test_tells_the_error_of_a_dictionary_with_those_of_what_it_holds_for_each_case():
    metadata = {"box": {"cases": {"first": BOX, "second": BOX}}}

    with pytest.raises(CaseMismatchError) as refusal:
        JsonFlexConfig(metadata).load_config({"box": {"x": -1}})

    assert {name: {told(error) for error in errors}
            for name, errors in refusal.value.cases.items()} == {
        name: {(ValueOutOfRangeError, "x", "box"), (UnauthorizedValueError, "box", "")}
        for name in ("first", "second")}


TWO_RANGES = {"cases": {"low": {"type": int, "max": 1023}, "high": {"type": int, "min": 49152}}}


@pytest.mark.parametrize("metadata, values, param, context", [
    ({"ports": {"type": list, "items": TWO_RANGES}}, {"ports": [80, 8080]}, "ports[1]", ""),
    ({"ports": {"type": dict, "items": TWO_RANGES}}, {"ports": {"web": 8080}}, "web", "ports"),
    ({"hosts": {"type": list, "items": {"type": dict, "params": {"port": TWO_RANGES}}}},
     {"hosts": [{"port": 80}, {"port": 8080}]}, "port", "hosts[1]"),
])
def test_names_the_place_of_a_value_that_follows_none_of_its_cases(metadata, values, param,
                                                                   context):
    with pytest.raises(CaseMismatchError) as refusal:
        JsonFlexConfig(metadata).load_config(values)

    assert (refusal.value.param, refusal.value.context) == (param, context)
    assert list(refusal.value.cases) == ["low", "high"]


def test_tells_on_one_line_cases_that_hold_a_value_that_follows_none_of_its_cases():
    metadata = {"host": {"cases": {
        "numbered": {"type": dict, "params": {"port": TWO_RANGES}},
        "named": {"type": dict, "params": {"port": {"type": str}}}}}}

    with pytest.raises(CaseMismatchError) as refusal:
        JsonFlexConfig(metadata).load_config({"host": {"port": 8080}})

    (inner,) = refusal.value.cases["numbered"]
    assert told(inner) == (CaseMismatchError, "port", "host")
    assert [type(error) for error in refusal.value.cases["named"]] == [BadValueTypeError]
    assert str(inner) in str(refusal.value)
    assert len(str(refusal.value).splitlines()) == 1


# --- The case a value was written for ---


@pytest.mark.parametrize("values, error, param, context", [
    ({"fill": {"shape": "radial", "start_color": BLACK, "end_color": BLACK, "ratio": 200}},
     ValueOutOfRangeError, "ratio", "fill"),
    ({"fill": {"shape": "linear", "start_color": BLACK, "end_color": BLACK, "center": [0, 0]}},
     BadNameError, "center", "fill"),
    ({"fill": {"shape": "linear", "start_color": [0, 0, 300], "end_color": BLACK}},
     ValueOutOfRangeError, "start_color[2]", "fill"),
    ({"fill": {"shape": "linear", "start_color": BLACK, "end_color": BLACK,
               "stops": [{"position": 0.5, "color": BLACK},
                         {"position": 0.5, "color": [0, 999, 0]}]}},
     ValueOutOfRangeError, "color[1]", "fill.stops[1]"),
    ({"fill": {"shape": "radial", "end_color": BLACK}},
     MissingMandatoryError, "start_color", "fill"),
    ({"window": {"size": 100, "background": {"shape": "linear", "start_color": BLACK}}},
     MissingMandatoryError, "end_color", "window.background"),
])
def test_tells_the_error_of_the_case_a_key_of_the_value_tells_it_was_written_for(
        values, error, param, context):
    """
    Given cases that are dictionaries, each with a key that takes values
    of its own (the shape of a gradient, « linear » for one case and
    « radial » for the other)
    When a value gives that key the value of one case, and breaks a rule
    Then the error is the one of that case, as if the parameter had no
    other: the key tells which case the value was written for. The errors
    of every case were told, the one that mattered among those of a case
    the value could not be.
    """
    assert told(refusal_of(values)) == (error, param, context)


def test_tells_every_error_of_the_case_a_value_was_written_for():
    error = refusal_of({"fill": {"shape": "radial", "start_color": [0, 0, 300], "ratio": 200,
                                 "depth": 1}})

    assert {told(one) for one in error.errors} == {
        (MissingMandatoryError, "end_color", "fill"), (BadNameError, "depth", "fill"),
        (ValueOutOfRangeError, "start_color[2]", "fill"),
        (ValueOutOfRangeError, "ratio", "fill")}


def form(kind, colour=None, kind_type=str):
    """A case that is a dictionary, told by its kind, and by its colour if
    it has one."""
    told_by = {"kind": {"type": kind_type, "values": kind}}
    if colour is not None:
        told_by["colour"] = {"type": str, "values": colour}
    return {"type": dict, "params": {**told_by, "size": {"type": int, "max": 9}}}


@pytest.mark.parametrize("cases, value, among", [
    pytest.param({"a": form(["a"]), "b": form(["b"])}, {"kind": "c", "size": 99}, ["a", "b"],
                 id="a_key_no_case_takes"),
    pytest.param({"a": form(["a", "x"]), "b": form(["b", "x"])}, {"kind": "x", "size": 99},
                 ["a", "b"], id="a_key_two_cases_take"),
    pytest.param({"a": form(["a"]), "b": form(["b"])}, {"size": 99}, ["a", "b"],
                 id="the_key_left_out"),
    pytest.param({"a": form(["a"]), "b": {"type": dict, "params": {
        "kind": {"type": str}, "size": {"type": int, "max": 9}}}},
        {"kind": "a", "size": 99}, ["a", "b"], id="a_key_one_case_gives_no_values"),
    pytest.param({"a": form(["a"]), "b": {"type": dict, "params": {
        "size": {"type": int, "max": 9}}}},
        {"kind": "a", "size": 99}, ["a", "b"], id="a_key_one_case_does_not_have"),
    pytest.param({"a": form(["a"], ["red"]), "b": form(["b"], ["blue"])},
                 {"kind": "a", "colour": "blue", "size": 99}, ["a", "b"],
                 id="two_keys_that_tell_two_cases"),
    pytest.param({"a": form(["a"], ["red"]), "b": form(["b"], ["red"]), "c": form(["c"], ["x"])},
                 {"kind": "b", "colour": "red", "size": 99}, None,
                 id="one_key_tells_a_case_and_another_tells_none"),
    pytest.param({"a": form([1], kind_type=int), "b": form([True], kind_type=bool)},
                 {"kind": True, "size": 99}, None, id="a_boolean_is_no_number_for_the_key"),
])
def test_tells_every_case_unless_one_key_tells_one_case(cases, value, among):
    """
    A key tells the case a value was written for when every case of the
    type of the value gives that key the values it takes, and one case
    only takes the value given. When no key does, or two keys tell two
    cases, the errors of every case are told (`among`); when one does, the
    error of its case alone (`among` is `None`).
    """
    with pytest.raises(ConfigError) as refusal:
        JsonFlexConfig({"form": {"cases": cases}}).load_config({"form": value})

    if among is None:
        assert type(refusal.value) is not CaseMismatchError
        assert all(error.param != "kind" for error in refusal.value.errors)
    else:
        assert type(refusal.value) is CaseMismatchError
        assert list(refusal.value.cases) == among


def test_follows_a_later_case_whatever_a_key_tells():
    """A key tells which errors to tell, not which case a value follows:
    a value that follows a case follows it."""
    cases = {"a": form(["a"]), "any": {"type": dict}}
    config = JsonFlexConfig({"form": {"cases": cases}})

    config.load_config({"form": {"kind": "a", "size": 99}})

    assert config.get_value("form") == {"kind": "a", "size": 99}


def test_takes_back_every_value_it_gave_for_parameters_that_have_none():
    """With no value, a parameter is read as its default value or as
    `None`: both are taken back, and every value is read as before."""
    config = loaded()
    read = {param: config.get_value(param) for param in METADATA}

    for param, value in read.items():
        config.set_value(param, value)

    assert repr({param: config.get_value(param) for param in METADATA}) == repr(read)
    assert config.get_config() == {"fill": BLACK}
