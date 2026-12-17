"""
The rules of the parameters, as the checks of a configuration read them.
They are made once from the metadata, which are refused if they could not
be applied as they read.
"""

import copy
import dataclasses
import math
import re
from collections.abc import Callable, Mapping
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
    "check": None, "values": None, "forbidden_values": None,
    "items": (list,), "params": (dict,),
    "size": (str, list), "min_size": (str, list), "max_size": (str, list),
    "regex": (str,),
    "min": (int, float), "max": (int, float),
}
## The key an application keeps in what it adds to the rules of a parameter
#  for itself: a dictionary the library does not read
_CUSTOM = "custom"


@dataclasses.dataclass(frozen=True, slots=True)
class _Rules:
    """
    The rules of one parameter, as the checks read them. They are made once
    from the metadata, which are not read again: a rule that is here was
    checked, and is applied as it was checked.
    """
    type: type
    mandatory: bool
    label: Any
    ## The rule of its own of the parameter, see `"check"`
    check: Callable[[str, Any, str], bool] | None
    values: Any
    forbidden_values: Any
    size: int | None
    min_size: int | None
    max_size: int | None
    ## The regular expression of `"regex"`
    pattern: re.Pattern[str] | None
    min: int | float | None
    max: int | float | None
    ## Type of the items of a list, `None` if any item goes
    item_type: type | None
    ## Rules of the parameters inside this one, by their names: those of a
    #  dictionary, or of each of the dictionaries a list holds. `None` if
    #  they are not described
    params: "Mapping[str, _Rules] | None"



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
        compiled[param] = _compile_param(rules, where, nested=bool(path))
    return compiled


def _compile_param(rules: Any, where: str, nested: bool) -> _Rules:
    """
    Reads the rules of one parameter, and refuses: a rule the library does
    not know, a rule whose value is not what it takes, a rule that is not
    for the type of the parameter, and rules no value can follow together.

    Parameters:
     * `rules`: the rules of the parameter, as the metadata give them
     * `where`: the parameter, named with what holds it
     * `nested`: whether the parameter is inside another

    Raises:
     * `MetadataError`
    """
    def refuse(message: str) -> NoReturn:
        raise MetadataError(f'"{where}" {message}')

    if not isinstance(rules, Mapping):
        raise MetadataError(f'The rules of "{where}" are not a dictionary')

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
    if "default" in rules:
        if nested:
            refuse("has a default value: only a parameter of the first "
                   "level takes one")
        if mandatory:
            refuse("is mandatory and has a default value, which would "
                   "never be read")

    ######## RULE OF ITS OWN
    if "check" in rules and not callable(rules["check"]):
        refuse('has a "check" that cannot be called')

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
            and any(value in forbidden_values for value in values)):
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

    ######## ITEMS OF A LIST
    item_type = None
    if "items" in rules:
        described = rules["items"]
        if isinstance(described, Mapping):
            # The rules of the items of a list: dictionaries, and the rules
            # of their parameters if they have any
            items = f"{where}[]"
            for rule in described:
                if rule not in ("type", "params", _CUSTOM):
                    raise MetadataError(
                        f'"{items}" has the rule {rule!r}: the items of a '
                        f'list take "type", "params" and "{_CUSTOM}" only')
            if not isinstance(described.get(_CUSTOM, {}), Mapping):
                raise MetadataError(
                    f'"{items}" has a "{_CUSTOM}" that is not a dictionary')
            if described.get("type") is not dict:
                raise MetadataError(
                    f'"{items}" is described by rules and is not of type '
                    "dict: a list holds values of one simple type, or "
                    "dictionaries")
            item_type = dict
            if "params" in described:
                params = _compile(described["params"], items)
        elif any(described is json_type for json_type in _TYPES):
            item_type = described
        else:
            refuse('has "items" that are neither a type of JSON nor the '
                   "rules of dictionaries")

    return _Rules(
        type=param_type, mandatory=mandatory, label=rules.get("label"),
        check=rules.get("check"), values=values,
        forbidden_values=forbidden_values, size=size, min_size=min_size,
        max_size=max_size, pattern=pattern, min=minimum, max=maximum,
        item_type=item_type, params=params)
