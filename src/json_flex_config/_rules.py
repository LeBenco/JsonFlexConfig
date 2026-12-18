"""
The rules of the parameters, as the checks of a configuration read them.
They are made once from the metadata, which are refused if they could not
be applied as they read.

The same rules describe a value wherever it stands: a parameter, an item
of a list, a value of a dictionary whose keys are free, a case of a
parameter. Only what belongs to a name (a default value, being mandatory)
depends on the place.
"""

import copy
import dataclasses
import math
import re
from collections.abc import Mapping
from typing import Any, NoReturn

from ._errors import MetadataError

## The rules of the parameters of a configuration, by their names
_Metadata = Mapping[str, Mapping[str, Any]]

## The types a value of JSON may have, null apart
_TYPES = (bool, int, float, str, list, dict)
## The rules a parameter may be given, each with the types of the parameters
#  it is for (`None`: all of them)
_RULE_TYPES: dict[str, tuple[type, ...] | None] = {
    "type": None, "mandatory": None, "default": None, "label": None,
    "custom": None,
    "values": None, "forbidden_values": None,
    "items": (list, dict), "params": (dict,),
    "size": (str, list), "min_size": (str, list), "max_size": (str, list),
    "regex": (str,),
    "min": (int, float), "max": (int, float),
}
## The key an application keeps in what it adds to the rules of a parameter
#  for itself: a dictionary the library does not read
_CUSTOM = "custom"
## The key of the cases of a parameter, in place of its type and of the
#  rules of its type
_CASES = "cases"
## What is written beside the cases of a parameter: what belongs to the
#  parameter whatever case its value follows
_BESIDE_CASES = ("mandatory", "default", "label", _CUSTOM)

## The places a value is described at: a parameter of the first level, a
#  parameter inside a dictionary, what a list or a dictionary whose keys are
#  free holds, a case of one of these
_FIRST_LEVEL, _NESTED, _ITEM, _CASE = "first level", "nested", "item", "case"
## Why the rules of a value do not take a rule at a place, by the place then
#  by the rule
_NOT_AT = {
    _FIRST_LEVEL: {},
    _NESTED: {
        "default": "has a default value: only a parameter of the first "
                   "level takes one",
    },
    _ITEM: {
        rule: f'has the rule "{rule}": what a list or a dictionary holds has '
              "no name, and is neither mandatory nor given a default value"
        for rule in ("mandatory", "default")
    },
    _CASE: {
        **{rule: f'has the rule "{rule}": what belongs to a parameter '
                 "whatever its case is written beside its cases"
           for rule in ("mandatory", "default", "label")},
        _CASES: "has cases: a case holds none",
    },
}


@dataclasses.dataclass(frozen=True, slots=True)
class _Rules:
    """
    The rules of one parameter, as the checks read them. They are made once
    from the metadata, which are not read again: a rule that is here was
    checked, and is applied as it was checked.
    """
    ## `None` for a parameter that has cases: each case has its type
    type: type | None
    mandatory: bool
    label: Any
    values: Any = None
    forbidden_values: Any = None
    size: int | None = None
    min_size: int | None = None
    max_size: int | None = None
    ## The regular expression of `"regex"`
    pattern: re.Pattern[str] | None = None
    min: int | float | None = None
    max: int | float | None = None
    ## Rules of what a list holds, or a dictionary whose keys are free:
    #  those of each item, or of each value. `None` if any goes
    items: "_Rules | None" = None
    ## Rules of the parameters inside a dictionary, by their names. `None`
    #  if they are not described
    params: "Mapping[str, _Rules] | None" = None
    ## Rules of each case of a parameter that has several, by the names of
    #  the cases and in the order they are tried in. `None` for a parameter
    #  that has its rules directly
    cases: "Mapping[str, _Rules] | None" = None



def _is_among(value: Any, values: Any) -> bool:
    """
    Whether a value is one of a few, as a file tells them apart: a boolean
    is no number, and a whole number is the decimal it stands for, down to
    what a list or a dictionary holds. Python finds `True` equal to 1.
    """
    return any(_is_same(value, one) for one in values)


def _is_same(one: Any, other: Any) -> bool:
    if isinstance(one, bool) or isinstance(other, bool):
        return one is other
    if isinstance(one, (int, float)) and isinstance(other, (int, float)):
        return one == other
    if type(one) is not type(other):
        return False
    if isinstance(one, list):
        return (len(one) == len(other)
                and all(map(_is_same, one, other)))
    if isinstance(one, dict):
        return (one.keys() == other.keys()
                and all(_is_same(one[key], other[key]) for key in one))
    return bool(one == other)


def _compile(metadata: Any, path: str) -> dict[str, _Rules]:
    """
    Recursive function that reads the rules of the parameters of one level,
    down to the parameters inside them, and refuses those that could not be
    applied as they read.

    Parameters:
     * `metadata`: the rules of the parameters of one level, by their names
     * `path`: what holds these parameters, empty for the first level

    Returns: the rules of these parameters, by their names.

    Raises:
     * `MetadataError`
    """
    if not isinstance(metadata, Mapping):
        holder = f'the parameters of "{path}"' if path else "the parameters"
        raise MetadataError(f"The rules of {holder} are not a dictionary")

    compiled = {}
    for param, rules in metadata.items():
        if not isinstance(param, str):
            raise MetadataError(
                f"The name of a parameter is not a text: {param!r}")
        where = f"{path}.{param}" if path else param
        compiled[param] = _compile_param(
            rules, where, _NESTED if path else _FIRST_LEVEL)
    return compiled


def _compile_param(rules: Any, where: str, place: str) -> _Rules:
    """
    Reads the rules of one value, and refuses: a rule the library does not
    know, a rule whose value is not what it takes, a rule that is not for
    the type of the value or for its place, and rules no value can follow
    together.

    Parameters:
     * `rules`: the rules of the value, as the metadata give them
     * `where`: the value, named with what holds it: `window.width` for a
       parameter inside another, `colour[]` for the items of a list,
       `sizes{}` for the values of a dictionary whose keys are free,
       `fill(linear)` for a case
     * `place`: the place the value is described at, one of `_NOT_AT`

    Raises:
     * `MetadataError`
    """
    def refuse(message: str) -> NoReturn:
        raise MetadataError(f'"{where}" {message}')

    if not isinstance(rules, Mapping):
        raise MetadataError(f'The rules of "{where}" are not a dictionary')

    ######## RULES THAT ARE NOT FOR THE PLACE OF THE VALUE
    for rule, reason in _NOT_AT[place].items():
        if rule in rules:
            refuse(reason)

    ######## CASES, IN PLACE OF A TYPE AND OF ITS RULES
    if _CASES in rules:
        return _compile_cases(rules, where)

    ######## TYPE
    if "type" not in rules:
        refuse("has no type")
    param_type = rules["type"]
    if not any(param_type is json_type for json_type in _TYPES):
        refuse("has a type that is not one of JSON: bool, int, float, str, "
               "list or dict")

    ######## RULES THAT ARE KNOWN, AND FOR THE TYPE
    for rule in rules:
        if rule not in _RULE_TYPES:
            refuse(f"has an unknown rule, {rule!r}: what the application "
                   f'adds for itself goes in "{_CUSTOM}"')
        rule_types = _RULE_TYPES[rule]
        if rule_types is not None and param_type not in rule_types:
            refuse(f'has the rule "{rule}", which is not for the type '
                   f"{param_type.__name__}")

    ######## WHAT THE APPLICATION ADDS FOR ITSELF
    if _CUSTOM in rules and not isinstance(rules[_CUSTOM], Mapping):
        refuse(f'has a "{_CUSTOM}" that is not a dictionary')

    ######## MANDATORY, DEFAULT VALUE
    mandatory = rules.get("mandatory", False)
    if type(mandatory) is not bool:
        refuse('has a "mandatory" that is neither True nor False')
    if "default" in rules and mandatory:
        refuse("is mandatory and has a default value, which would "
               "never be read")

    ######## VALUES AUTHORIZED AND FORBIDDEN
    kept: dict[str, Any] = {"values": None, "forbidden_values": None}
    for rule in kept:
        if rule not in rules:
            continue
        given = rules[rule]
        # The authorized values may be the keys of a dictionary, which
        # gives each what the application wants: a name to show, for one
        if not isinstance(given, (list, tuple, set, frozenset)) and not (
                rule == "values" and isinstance(given, Mapping)):
            refuse(f'has "{rule}" that are not a list, a tuple or a set'
                   + (" (or a dictionary)" if rule == "values" else ""))
        for value in given:
            # A whole number stands for a decimal, as in a configuration
            if (type(value) is not param_type
                    and not (param_type is float and type(value) is int)):
                refuse(f'has in "{rule}" a value that is not of its type: '
                       f"{value!r}")
        # Copies: the metadata stay the caller's, who may change them
        # afterwards. Of a dictionary, the keys alone are kept: they are
        # what a value is looked for in, and what an error tells
        if isinstance(given, (list, tuple)):
            kept[rule] = copy.deepcopy(given)
        else:
            kept[rule] = tuple(given)
    values = kept["values"]
    forbidden_values = kept["forbidden_values"]
    if (values is not None and forbidden_values is not None
            and any(_is_among(value, forbidden_values) for value in values)):
        refuse("has a value both authorized and forbidden")

    ######## SIZES
    for rule in ("size", "min_size", "max_size"):
        if rule in rules and (type(rules[rule]) is not int
                              or rules[rule] < 0):
            refuse(f'has a "{rule}" that is not a whole number, zero or more')
    size = rules.get("size")
    min_size = rules.get("min_size")
    max_size = rules.get("max_size")
    if size is not None and (min_size is not None or max_size is not None):
        refuse('has a "size" and a bound of size: one or the other')
    if min_size is not None and max_size is not None and min_size > max_size:
        refuse('has a "min_size" over its "max_size"')

    ######## PATTERN
    pattern = None
    if "regex" in rules:
        if not isinstance(rules["regex"], str):
            refuse('has a "regex" that is not a text')
        try:
            pattern = re.compile(rules["regex"])
        except re.error as error:
            raise MetadataError(
                f'"{where}" has a "regex" that is not a regular expression: '
                f"{error}") from error

    ######## BOUNDS
    # A bound may be infinite, which a value may not
    for rule in ("min", "max"):
        if rule in rules and (type(rules[rule]) not in (int, float)
                              or math.isnan(rules[rule])):
            refuse(f'has a "{rule}" that is not a number')
    minimum = rules.get("min")
    maximum = rules.get("max")
    if minimum is not None and maximum is not None and minimum > maximum:
        refuse('has a "min" over its "max"')

    ######## PARAMETERS INSIDE A DICTIONARY
    params = None
    if "params" in rules:
        params = _compile(rules["params"], where)

    ######## ITEMS OF A LIST, VALUES OF A DICTIONARY WHOSE KEYS ARE FREE
    items = None
    if "items" in rules:
        if "params" in rules:
            refuse('has "items" and "params": a dictionary has either '
                   "parameters that are named or keys that are free")
        described = rules["items"]
        held = f"{where}[]" if param_type is list else f"{where}{{}}"
        if isinstance(described, Mapping):
            items = _compile_param(described, held, _ITEM)
        elif any(described is json_type for json_type in _TYPES):
            # A type alone stands for the rules that give this type only
            items = _compile_param({"type": described}, held, _ITEM)
        else:
            refuse('has "items" that are neither a type of JSON nor the '
                   "rules of what it holds")

    return _Rules(
        type=param_type, mandatory=mandatory, label=rules.get("label"),
        values=values,
        forbidden_values=forbidden_values, size=size, min_size=min_size,
        max_size=max_size, pattern=pattern, min=minimum, max=maximum,
        items=items, params=params)


def _compile_cases(rules: Mapping[str, Any], where: str) -> _Rules:
    """
    Reads the rules of a value that has cases: what belongs to the value
    whatever its case, written beside the cases, then each case, which is
    read as the rules of any value.

    Parameters:
     * `rules`: the rules of the value, which hold `"cases"`. The rules
       that are not for its place were refused already
     * `where`: the value, named with what holds it

    Raises:
     * `MetadataError`
    """
    def refuse(message: str) -> NoReturn:
        raise MetadataError(f'"{where}" {message}')

    ######## NOTHING BUT WHAT BELONGS TO THE VALUE WHATEVER ITS CASE
    for rule in rules:
        if rule == _CASES or rule in _BESIDE_CASES:
            continue
        if rule not in _RULE_TYPES:
            refuse(f"has an unknown rule, {rule!r}: what the application "
                   f'adds for itself goes in "{_CUSTOM}"')
        refuse(f'has cases and the rule "{rule}": the type of a value and '
               "the rules of its type are written in each of its cases")

    if _CUSTOM in rules and not isinstance(rules[_CUSTOM], Mapping):
        refuse(f'has a "{_CUSTOM}" that is not a dictionary')
    mandatory = rules.get("mandatory", False)
    if type(mandatory) is not bool:
        refuse('has a "mandatory" that is neither True nor False')
    if "default" in rules and mandatory:
        refuse("is mandatory and has a default value, which would "
               "never be read")

    ######## THE CASES
    described = rules[_CASES]
    if not isinstance(described, Mapping):
        refuse(f'has "{_CASES}" that are not a dictionary of rules, by the '
               "names of the cases")
    # A value is written in one way only: with one case, its rules are
    # those of the value
    if len(described) < 2:
        refuse("has fewer than two cases: the rules of one case are "
               "written as the rules of the value itself")
    cases = {}
    for name, case in described.items():
        if not isinstance(name, str) or not name:
            refuse(f"has a case whose name is not a text, or is empty: "
                   f"{name!r}")
        cases[name] = _compile_param(case, f"{where}({name})", _CASE)

    return _Rules(type=None, mandatory=mandatory, label=rules.get("label"),
                  cases=cases)
