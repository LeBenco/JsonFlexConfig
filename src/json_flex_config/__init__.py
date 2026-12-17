"""
JsonFlexConfig: a configuration held in a JSON file, checked against rules
declared in a Python dictionary, with read and write access to its values.

See the class `JsonFlexConfig`.
"""

# MIT License
#
# Copyright (c) 2024 Benco
#
# Permission is hereby granted, free of charge, to any person obtaining a copy
# of this software and associated documentation files (the "Software"), to deal
# in the Software without restriction, including without limitation the rights
# to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
# copies of the Software, and to permit persons to whom the Software is
# furnished to do so, subject to the following conditions:
#
# The above copyright notice and this permission notice shall be included in all
# copies or substantial portions of the Software.
#
# THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
# IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
# FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
# AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
# LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
# OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
# SOFTWARE.

import contextlib
import copy
import dataclasses
import json
import math
import os
import re
import shutil
from collections.abc import Callable, Mapping
from typing import Any, NoReturn

__all__ = [
    "JsonFlexConfig",
    "ConfigError", "BadJsonError", "BadNameError", "BadSequenceSizeError",
    "BadValueTypeError", "MissingMandatoryError", "NotAnObjectError",
    "RegexMismatchError", "UnauthorizedValueError", "ValueOutOfRangeError",
    "MetadataError", "UnknownParamError",
]

## The rules of the parameters of a configuration, by their names
_Metadata = Mapping[str, Mapping[str, Any]]
## A file, as `open` takes it
_FilePath = str | os.PathLike[str]

## The types a value of JSON may have, null apart
_TYPES = (bool, int, float, str, list, dict)
## The rules a parameter may be given, each with the types of the parameters
#  it is for (`None`: all of them)
_RULE_TYPES: dict[str, tuple[type, ...] | None] = {
    "type": None, "mandatory": None, "default": None, "label": None,
    "check": None, "values": None, "forbidden_values": None,
    "content": (list, dict),
    "size": (str, list), "min_size": (str, list), "max_size": (str, list),
    "regex": (str,),
    "min": (int, float), "max": (int, float),
}
## Start of the names of the keys an application adds to the metadata for
#  itself: the library does not read them, and gives no rule such a name
_APPLICATION_PREFIX = "x_"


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
    content: "Mapping[str, _Rules] | None"

###############################################################################
############################## JSON Flex Config ###############################

class JsonFlexConfig:
    """
    # Description

    _JsonFlexConfig_ allows for the management of configurations based on
    metadata describing all the parameters to be used. The configuration data
    is stored in a JSON file as a set of key/value pairs associating the name
    of each parameter with its value. Once loaded (and if the configuration
    data is valid), the `JsonFlexConfig` object can be queried for the value of
    a parameter (if not present, a default value can be returned). Parameter
    values can be modified, and the new values stored in the configuration file
    (only if explicitly requested). Sub-parameters with specific validation
    rules can be nested within parameters, enabling a sophisticated file
    structure.

    Compared with more advanced configuration management libraries such as
    Pydantic, _JsonFlexConfig_ offers a similar level of interaction with
    configuration files, but is limited to handling JSON format. However, it
    provides a concise and highly readable declaration of standard rules within
    a single Python structure, which can be defined directly in the code
    without the need for external files. This approach bypasses some of the
    common complexities found in more advanced libraries, such as the need to
    implement multiple functions or subclasses or manage separate configuration
    files in (yet) another format. While tools like Pydantic excel in enabling
    the implementation of custom validators and supporting a variety of formats,
    which can be particularly useful in complex scenarios, _JsonFlexConfig_
    remains a practical choice for many applications. Despite its simplicity,
    _JsonFlexConfig_ offers a sophisticated level of validation through
    standard rule definitions, typically surpassing that of ConfigParser (at
    least in its default configuration). One can leverage these advanced
    features using only Python (and JSON of course), without the need for
    additional files in other formats or complex code structures.


    # General usage

    To use _JsonFlexConfig_, four steps must be applied:

    1. Create Validation Rules<br>
       Define a metadata dictionary that outlines the validation rules. This
       metadata describes aspects such as parameter types, whether they are
       mandatory or optional, default values, etc. These rules will be used to
       load and validate the data.
    2. Instantiate `JsonFlexConfig`<br>
       Create a `JsonFlexConfig` object using the previously defined metadata.
    3. Load and Validate Data<br>
       Open a JSON configuration file with the `JsonFlexConfig` object.
       Alternatively, data can be loaded directly from a Python dictionary,
       providing it has the same structure as the data a JSON parser would
       create. The JSON file must contain a dictionary where each key is a
       string representing a parameter name, and the corresponding value is
       that parameter's content. The data will be validated according to the
       rules defined in the metadata. If any rule fails validation, an
       exception will be raised.
    4. Access Configuration Data<br>
       Once the data is validated, access its content using the parameter names.

    # Common rules

    A `JsonFlexConfig` object requires metadata that describes the expected
    format of the configuration file. This is a dictionary, associating a
    parameter's name to a format description. A format description is again a
    dictionary of all the rules applying to the parameter. Seven different type
    of rules can be defined, in the form of pairs of keys (a string containing
    the name of the rule type) / values (the rule itself):
     * `"type"` (`type`):
       Parameter's type. This must be the actual Python type of a value of
       JSON: `bool`, `int`, `float`, `str`, `list` or `dict`. A value must
       be of exactly this type (a boolean is not an integer), with one
       exception: a whole number is taken for the `float` it stands for.
     * `"mandatory"` (`bool`):
       If defined and set to `True`, the parameter has to be defined in the
       configuration file.
     * `"default"` (object of the same type as the value of `"type"`, optional):
       Only for non-mandatory parameters. If set, requesting for a parameter
       not in the configuration file will return the default value instead of
       `None`. The default value must follow the rules of its parameter, and
       only the parameters of the first level take one, not those nested in
       a list or a dictionary.
     * `"values"` (`list` of objects of the same type as the value of `"type"`,
     optional):
       List of all authorized values. Any value not in this list will raise an
       exception. It may also be a dictionary: its keys are the authorized
       values, and what each is mapped to is at the developer's disposal, like
       `"label"` (the name to display for the value, for instance).
     * `"forbidden_values"` (`list` of objects of the same type as the value of
     `"type"`, optional):
       List of all forbidden_values values. Any value in this list will raise
       an exception.
     * `"label"` (`str`):
       String describing the parameter, at the developer's disposal for display
       purposes.
     * `"check"` (function, optional):
       A rule of its own, for a value the other rules cannot describe. It is
       called before the other rules, with the name of the parameter, its
       value and the path of what holds the parameter. It raises a
       `ConfigError` to refuse the value, returns `True` when it has
       checked the value itself, and `False` to leave it to the other rules.

    `null` (`None` in Python) is a value of no type: a configuration that
    sets a parameter to it is refused, at any depth. A parameter that has no
    value is left out, and its default value, if it has one, is read.


    # Type-specific rules
    
    When dealing with list parameters, four other rules can be applied:
     * `"content"` (`type` or `dict`):<br>
       Type of the items in the list. If defined, every item in the list must
       be of this type. If the list contains scalar values, `"content"` must be
       set to their corresponding `type`. If the list contains dictionaries of
       sub-parameters, `"content"` must be a dictionary of two rules: `"type"`,
       set to `dict`, and `"content"`, the rules of every sub-parameter,
       following the same structure as the general metadata. This means that a
       list can only contain elements of the same type, whether scalars or
       dictionaries. Without `"content"`, the items of the list are not checked.
     * `"size"` (`int`, optional):<br>
       number of objects in the list.
     * `"min_size"` (`int`, optional):<br>
       minimum number of objects in the list.
     * `"max_size"` (`int`, optional):<br>
       maximum number of objects in the list.

    When dealing with dictionary parameters, one additional rule can be applied:
     * `"content"`:
       A dictionary containing metadata description of sub-parameters. This
       dictionary must contain a list of keys associated with the specific
       rules applied to each key. These specific pairs of names/rules follow
       the same structure as the general metadata. Each sub-parameter within
       the dictionary can have its specific rules, including type, mandatory
       status, and other constraints.

    When dealing with string parameters, four other rules can be applied:
     * `"regex"` (`str`, optional):<br>
        regular expression that the whole string must match (in the `re`
        format)
     * `"size"` (`int`, optional):<br>
       number of characters in the string.
     * `"min_size"` (`int`, optional):<br>
       minimum number of characters in the string.
     * `"max_size"` (`int`, optional):<br>
       maximum number of characters in the string.

    When dealing with numeric parameters (`int` or `float`), two additional
    rules can be applied:
     * `"min"` (`int` or `float`, optional):<br>
       Minimum value of the parameter.
     * `"max"` (`int` or `float`, optional):<br>
       Maximum value of the parameter.

    Note that defining a `float` parameter and providing an `int` bound is
    perfectly valid, since Python allows value comparison between those types.
    The numbers Python reads and JSON does not hold (`NaN`, `Infinity` and
    `-Infinity`) are always refused, wherever they stand.

    Important note: the metadata are read once, when the object is built, and
    changing them afterwards changes nothing. A `MetadataError` is raised then
    if they could not be applied as they read:
     * a rule the library does not know, a misspelt one for instance;
     * a rule whose value is not what the rule takes: a `"regex"` that is not
       a regular expression, a negative `"size"`, a `"type"` that is not one of
       JSON, authorized or forbidden values that are not of the type of the
       parameter;
     * a rule that is not for the type of its parameter, such as `"min"` for a
       string;
     * rules that no value can follow together: a `"min"` greater than a
       `"max"`, a `"size"` with a `"min_size"`, a value at the same time
       authorized and forbidden, a mandatory parameter with a default value;
     * a default value that breaks the rules of its parameter, or one given to
       a parameter nested in another.

    What cannot be told this way remains up to the user, for example a string
    size incompatible with a RegEx.


    # Additional metadata

    In addition to these rules, the metadata can hold keys of the application's
    own, whose names start with `x_`. The library does not read them, whatever
    their form, and will never give such a name to a rule, making them useful
    for extending this library's functions (for example, specifying widget type
    and attributes in order to automate the creation of the corresponding
    widget). Any other key the library does not know is refused.


    # Reading, changing and saving

    Once a configuration is loaded (`load_file`, `load_json` or `set_config`):
     * `get_value` returns the value of a parameter, its default value if the
       configuration does not set it, or `None`. What is returned is a copy,
       and a list is returned as a tuple: a value is changed by `set_value`
       only.
     * `set_value` checks a new value against the rules, and keeps it if it
       follows them. Nothing is written to the file yet.
     * `unset_value` leaves a parameter without a value: its default value, if
       it has one, is read from then on.
     * `save` writes the configuration to its file, or to another one. The
       file is replaced at once: if writing fails, it holds what it held
       before (the folder of the file must be writable). Characters are
       written as they are, in UTF-8.
     * `discard_changes` comes back to the values last loaded or saved.
     * `get_config` returns a copy of the whole configuration, `get_label`
       the label of a parameter, and `get_metadata` the metadata.


    # Exceptions

    When loading a configuration or setting a value, the following exceptions
    can be raised in case of invalid configuration data. All of them are
    `ConfigError`:
     * `BadJsonError`: Raised when a configuration file or text is not JSON.
     * `NotAnObjectError`: Raised when a configuration is not a JSON object.
     * `BadNameError`: Raised when a param name is not defined in the
                       metadata.
     * `BadValueTypeError`: Raised when a value does not match the expected
                            type.
     * `MissingMandatoryError`: Raised when a mandatory param is missing
     * `ValueOutOfRangeError`: Raised when a digital param value is out of
                               range.
     * `UnauthorizedValueError`: Raised when a param value is not in the
                                 set of authorized values or is in the set
                                 of forbidden values.
     * `BadSequenceSizeError`: Raised when a sequence param size is wrong
     * `RegexMismatchError`: Raised when a string doesn't match a RegEx.

    These exceptions include the complete path of the parameter that
    triggered the error, along with specific information such as expected
    values or size. A `"check"` rule refuses a value by raising one of them,
    built with the name of the parameter, what is wrong with it, and the
    path the rule was given.

    Three other exceptions tell an error of the program, not of a
    configuration, and are no `ConfigError`:
     * `MetadataError`: Raised when the object is built with wrong metadata.
     * `UnknownParamError` (a `LookupError`): Raised when reading or setting
       a param that is not in the metadata.
     * `RuntimeError`: Raised when a configuration is used before one is
       loaded.


    # Example

    Here is an example that creates metadata, loads a configuration file using
    the defined structure, and manipulates parameter values:
    ```python
    metadata = {
        "database_path" : {
            "type": str,
            "mandatory": True,
            "label": "Path to the database",
            "x_ui": "DirPicker" # a key of the application's own
        },
        "lists": {
            "type": list,
            "content": {
                "type": dict,
                "content": {
                    "name": {
                        "type": str,
                        "mandatory": True
                    },
                    "query": {
                        "type": str,
                        "mandatory": True
                    },
                    "mode": {
                        "type": str,
                        "mandatory": True,
                        "values": ("smart", "static") # `tuple` can be used
                                                    # instead of `list`
                    }
                }
            },
            "label": None
        },
        'ui_language': {
            "type": str,
            "label": "Interface language",
            "default": "en",
            "values":["en", "fr"],
            "x_ui": "Select" # a key of the application's own
        },
        "colors" :{
            "type": dict,
            "content": {
                "back": {
                    "type": dict,
                    "content": {
                        "regular": {
                            "type": list,
                            "size": 3,
                            "content": int,
                            "mandatory": True
                        },
                        "transparent": {
                            "type": list,
                            "size": 4,
                            "content": int
                        }
                    }
                }
            }
        }
    }

    manager = JsonFlexConfig(metadata)
    manager.load_json(json_code)

    print(manager.get_value("database_path"))
    manager.set_value("ui_language", "fr")
    ```
    This code loads JSON files that can declare four parameters:
     * `"database_path"`: a string, that is mandatory.
     * `"lists"`: an optional list. In this list, every item is a dictionary
       that contains the following key/value pairs:
         * `"name"`: a mandatory string
         * `"query"`: a mandatory string
         * `"mode"`: a mandatory string, for which only two values are valid:
           `"smart"` and `"static"`.
     * `"ui_language"`: an optional string, for which only two values are
       valid: `"en"` and `"fr"`. If the parameter is not in the configuration
       file, requesting for `"ui_language"` returns `"en"`.
     * `"colors"`: an optional dictionary that contains one key, `"back"`,
       itself a dictionary that contains the following key/value pairs:
         * `"regular"`: a mandatory list of three `int`
         * `"transparent"`: an optional list of four `int`

    Applying this code to the following JSON file:
    ```json
    {
        "database_path": "./db",
        "lists": [
            {
                "name": "All", 
                "query": "select *",
                "mode": "smart"
            },
            {
                "name": "SF, Fantasy",
                "query": "select * where genre='125'",
                "mode": "smart"
            },
            {
                "name": "MCU",
                "query": "1542",
                "mode": "smart"
            }
        ],
        "colors" :{
            "back": {
                "regular": [255, 255, 255]
            }
        }
    }
    ```

    displays:
    ```
    ./db
    ```

    and add a new parameter `ui_language` set to `"fr"`. But with this JSON
    file, it doesn't work:
    ```json
    {
        "database_path": "./db",
        "lists": [
            {
                "name": "All", 
                "query": "select *",
                "mode": "smart"
            },
            {
                "name": "SF, Fantasy",
                "query": "select * where genre='125'",
                "mode": "smart"
            },
            {
                "name": "MCU",
                "query": "1542"
            }
        ],
        "colors" :{
            "back": {
                "regular": [255, 255, 255]
            }
        }
    }
    ```

    Because the third item of `lists` misses the parameter `mode` which is
    mandatory according to the metadata. Loading this JSON file thus raises a
    `MissingMandatoryError` with message: `Parameter error: missing
    mandatory "mode" in "lists[2]"`.
    """

    def __init__(self, metadata: _Metadata) -> None:
        """
        Parameters:
         * `metadata`: the rules of the parameters, by their names

        Raises:
         * `MetadataError` if the metadata could not be applied as they
           read: see « Common rules » in the documentation of the class.
        """
        self._metadata = metadata
        ## The rules of the parameters, by their names: what the metadata
        #  say, read once
        self._rules = _compile(metadata, "")
        ## Default values of the parameters that have one, as they are read
        self._defaults = self._check_defaults(metadata)
        ## Path of the file the configuration was loaded from, if any
        self._path: _FilePath | None = None
        ## The configuration, `None` until one is loaded
        self._config: dict[str, Any] | None = None
        ## Configuration to come back to when the changes are discarded,
        #  `None` when nothing was changed since it was loaded or saved
        self._previous: dict[str, Any] | None = None

    def get_metadata(self) -> _Metadata:
        """
        Returns the metadata the object was built with. They were read
        when it was built: changing them changes nothing to its rules.
        """
        return self._metadata

    def load_file(self, path: _FilePath) -> None:
        """
        Loads the configuration a JSON file holds. The file is the one
        `save` writes to afterwards.

        Raises:
         * `OSError` if the file cannot be read.
         * A `ConfigError` if the file is not JSON, or breaks a rule. The
           configuration held before, if any, is kept.
        """
        # Read as UTF-8, with the byte order mark some editors write at the
        # head of a file taken away if there is one: JSON refuses it, and a
        # file saved by Notepad or written by PowerShell could not be read
        with open(path, "r", encoding="utf-8-sig") as f:
            text = f.read()
        self._load(text, path)
        self._path = path

    def load_json(self, text: str) -> None:
        """
        Loads the configuration a JSON text holds.

        Raises:
         * A `ConfigError` if the text is not JSON, or breaks a rule. The
           configuration held before, if any, is kept.
        """
        self._load(text, None)

    def _load(self, text: str, path: _FilePath | None) -> None:
        # A text that is not JSON is an error of the configuration, told
        # with its file: the error of the JSON reader names none. So is a
        # text the reader gives up on: values held in one another deeper
        # than it follows, or a number longer than Python reads, which it
        # tells by other errors
        try:
            config = json.loads(text, parse_constant=_refuse_constant)
        except (ValueError, RecursionError) as error:
            raise BadJsonError(path, error) from error
        self.set_config(config)

    def set_config(self, config: dict[str, Any]) -> None:
        """
        Takes a dictionary for the configuration, as a JSON reader would
        have made it. The changes made before cannot be discarded any more.

        Raises:
         * A `ConfigError` if the configuration breaks a rule. The
           configuration held before, if any, is kept.
        """
        # A copy is checked and kept: the dictionary given stays the
        # caller's, who may change it afterwards, and the checks change what
        # they read (a whole number becomes the decimal it stands for)
        config = copy.deepcopy(config)
        # A file may hold any value of JSON: the rules are those of an object
        if not isinstance(config, dict):
            raise NotAnObjectError(config)
        self._check_config(config, self._rules)
        for param, value in config.items():
            _refuse_non_finite(param, value)
        self._config = config
        self._previous = None

    def get_config(self) -> dict[str, Any]:
        """
        Returns a copy of the whole configuration, as it would be saved:
        without the default values.
        """
        # A copy, as for `get_value`: changed in place, the configuration
        # would escape the checks, and its changes could not be discarded
        return copy.deepcopy(self._loaded())

    def save(self, path: _FilePath | None = None) -> None:
        """
        Writes the configuration to a file: the one given, otherwise the one
        it was loaded from. The changes made before cannot be discarded any
        more. The file holds afterwards either the whole configuration or,
        if writing fails, what it held before: never a part of it. For that,
        the configuration is written to a file beside it, which then takes
        its place: the folder of the file must be writable.

        Raises:
         * `ValueError` if no file is given and none was loaded.
         * `OSError` if the file cannot be written.
        """
        config = self._loaded()
        if path is None:
            path = self._path
        if path is None:
            raise ValueError("No file to save the configuration to: none was "
                             "given, and it was not loaded from a file")

        # The text is made before any file is touched: a failure to make it
        # leaves the file as it was
        text = json.dumps(config, indent=4, ensure_ascii=False,
                          allow_nan=False)
        _write_atomically(path, text)
        self._previous = None

    def discard_changes(self) -> None:
        """
        Comes back to the configuration as it was last loaded or saved,
        giving up the values set since.
        """
        if self._previous is not None:
            self._config = self._previous
            self._previous = None

    def get_value(self, param: str) -> Any:
        """
        Returns the value of a parameter: the one the configuration gives
        it, otherwise its default value, otherwise `None`.

        What is returned is a copy, and a list is returned as a tuple: a
        value is changed by `set_value` only.

        Raises:
         * `UnknownParamError` if the parameter is not in the metadata.
        """
        config = self._loaded()
        if param not in self._rules:
            raise UnknownParamError(self._path, param)

        if param in config:
            value = config[param]
        else:
            value = self._defaults.get(param)

        # What is given is a copy, down to the dicts a list holds: a value
        # changed in place would escape the checks of `set_value`, and
        # `discard_changes` could not take it back
        if isinstance(value, list):
            return tuple(copy.deepcopy(value))
        return copy.deepcopy(value)

    def get_label(self, param: str) -> Any:
        """
        Returns the label of a parameter defined in the metadata, or `None`
        if it has none.

        Raises:
         * `UnknownParamError` if the parameter is not in the metadata.
        """
        if param not in self._rules:
            raise UnknownParamError(self._path, param)
        return self._rules[param].label

    def set_value(self, param: str, value: Any) -> None:
        """
        Sets the value of a parameter. Nothing is written to the file until
        `save` is called, and `discard_changes` takes the value back.

        Raises:
         * `UnknownParamError` if the parameter is not in the metadata.
         * A `ConfigError` if the value breaks a rule. `None` is no value:
           `unset_value` leaves a parameter without one. The configuration
           is then left unchanged.
        """
        config = self._loaded()
        if param not in self._rules:
            raise UnknownParamError(self._path, param)

        # A copy is kept, for the same reason as in `get_value`: the value
        # given stays the caller's, who may change it afterwards
        new_config = config.copy()
        new_config[param] = copy.deepcopy(value)
        self._check_config(new_config, self._rules)
        _refuse_non_finite(param, new_config[param])
        self._change(new_config)

    def unset_value(self, param: str) -> None:
        """
        Leaves a parameter without a value: its default value, if it has
        one, is read from then on, and the parameter is left out of the
        file when it is saved. `discard_changes` gives its value back.

        Raises:
         * `UnknownParamError` if the parameter is not in the metadata.
         * `MissingMandatoryError` if the parameter is mandatory. The
           configuration is then left unchanged.
        """
        config = self._loaded()
        if param not in self._rules:
            raise UnknownParamError(self._path, param)

        new_config = config.copy()
        new_config.pop(param, None)
        self._check_config(new_config, self._rules)
        self._change(new_config)

    def _change(self, new_config: dict[str, Any]) -> None:
        """
        Takes for the configuration one that was checked. The one held is
        kept for `discard_changes`, unless an older one already is.
        """
        if self._previous is None:
            self._previous = self._config
        self._config = new_config

    def _loaded(self) -> dict[str, Any]:
        """
        Returns the configuration.

        Raises:
         * `RuntimeError` if none was loaded yet.
        """
        if self._config is None:
            raise RuntimeError("No configuration is loaded: load_file, "
                               "load_json or set_config must be called first")
        return self._config

    def _check_defaults(self, metadata: _Metadata) -> dict[str, Any]:
        """
        Checks the default values against the rules of their parameters.

        Returns: the default values of the parameters that have one, as
        they are read (a whole number given for a decimal is that decimal).

        Raises:
         * `MetadataError`
        """
        defaults = {}
        for param, rules in metadata.items():
            if "default" not in rules:
                continue
            # A copy: the checks change what they read, and the metadata
            # stay the caller's, who may change them afterwards
            default = {param: copy.deepcopy(rules["default"])}
            try:
                self._check_config(default, {param: self._rules[param]})
                _refuse_non_finite(param, default[param])
            except ConfigError as error:
                raise MetadataError(f"Wrong default value: {error}") from error
            defaults[param] = default[param]
        return defaults

    def _check_config(self, config: dict[str, Any],
                      all_rules: Mapping[str, _Rules],
                      param_path: str = "") -> None:
        """
        Recursive function that validates the configuration data against the
        rules defined in the metadata. The function calls itself recursively
        for nested dictionary structures.

        This function performs the following verifications:
         1. Checks for mandatory parameters at the root level
         2. Verifies that all root parameters are defined in the metadata.
         3. Validates each parameter's value against general and specific rules
           in this order:
             a. The rule of its own of the parameter, if it has one, which
                may stand for all the others.
             b. Type validation against the expected type in metadata.
             c. Type-specific rules:
                 * For strings and lists: size validation.
                 * For strings: the regular expression.
                 * For lists: element type checking (whether simple or
                   recursive for sub-parameters).
                 * For dictionaries: recursive validation of sub-parameters.
                 * For numeric values: range checking (min/max).
             d. Validation against the set of authorized values, then
                against the set of forbidden values, if specified.

        A parameter set to `None` is refused: null is a value of no type,
        and a parameter that has no value is left out.

        If any check fails to validate `config` against `metadata`, the
        corresponding exception is raised, and the validation process is
        interrupted.

        Parameters:
         * `config` (`dict`): The content of the configuration. A whole
           number given for a decimal is replaced in it by that decimal.
         * `all_rules`: The rules that applies to the configuration data,
           by the names of the parameters.
         * `param_path` (`str`, optional): The path to the parameter in the
           configuration, used by exceptions for error reporting.

        Raises:
         * `BadNameError`: Raised when a param name is not defined in the
                           metadata.
         * `BadValueTypeError`: Raised when a scalar value does not match
                                the expected type.
         * `MissingMandatoryError`: Raised when a mandatory param is missing
         * `ValueOutOfRangeError`: Raised when a digital param value is out
                                   of range.
         * `UnauthorizedValueError`: Raised when a param value is not in
                                     the set of authorized values or is in
                                     the set of forbidden values.
         * `BadSequenceSizeError`: Raised when a sequence param size is wrong
         * `RegexMismatchError`: Raised when a string doesn't match a RegEx.

        All exceptions include the complete path of the parameter that
        triggered the error, along with specific information such as expected
        values or size.
        """
        ## Raise an exception if mandatory root parameters are missing
        self._check_mandatory(config, all_rules, param_path)

        ## Raise an exception if root parameters are not valid
        self._check_param_names(config, all_rules, param_path)

        ## Check content of `config`
        for param in config:
            value = config[param]
            rules = all_rules[param]

            ######## NULL, A VALUE OF NO TYPE
            # Refused before the rule of its own of the parameter, which
            # is written for values
            if value is None:
                raise BadValueTypeError(param, None, rules.type, param_path)

            ######## RULE OF ITS OWN, WHICH MAY STAND FOR THE OTHERS
            if (rules.check is not None
                    and rules.check(param, value, param_path)):
                continue

            ######## GENERAL CHECK FOR TYPE
            # A whole number written for a decimal one (« 1 » for
            # « 1.0 », in a file written by hand) is the decimal it
            # stands for. A boolean is not taken for a number
            if rules.type is float and type(value) is int:
                value = config[param] = float(value)
            if type(value) is not rules.type:
                raise BadValueTypeError(param, value, rules.type, param_path)

            # From here the value is of the type of its parameter, and the
            # rules below are given to the parameters of their types only

            ######## SIZE OF A TEXT OR OF A LIST
            if rules.size is not None and len(value) != rules.size:
                raise BadSequenceSizeError(param, len(value), rules.size,
                                           "not equal to", param_path)
            if rules.min_size is not None and len(value) < rules.min_size:
                raise BadSequenceSizeError(param, len(value), rules.min_size,
                                           "below min size of", param_path)
            if rules.max_size is not None and len(value) > rules.max_size:
                raise BadSequenceSizeError(param, len(value), rules.max_size,
                                           "over max size of", param_path)

            ######## PATTERN OF A TEXT
            # The whole text matches, not its beginning only
            if (rules.pattern is not None
                    and not rules.pattern.fullmatch(value)):
                raise RegexMismatchError(param, rules.pattern.pattern,
                                         param_path)

            ######## ITEMS OF A LIST, PARAMETERS INSIDE A DICTIONARY
            full_param = f"{param_path}.{param}" if param_path else param
            if rules.item_type is not None:
                for index, item in enumerate(value):
                    # A whole number is the decimal it stands for, in a
                    # list as in a parameter
                    if rules.item_type is float and type(item) is int:
                        item = value[index] = float(item)
                    if type(item) is not rules.item_type:
                        raise BadValueTypeError(param, item, rules.item_type,
                                                param_path)
                    # The parameters inside a dictionary of the list are
                    # named by the list and the place of the dictionary
                    if rules.content is not None:
                        self._check_config(item, rules.content,
                                           f"{full_param}[{index}]")
            elif rules.content is not None:
                self._check_config(value, rules.content, full_param)

            ######## BOUNDS OF A NUMBER
            if rules.min is not None and value < rules.min:
                raise ValueOutOfRangeError(param, value, rules.min,
                                           param_path)
            if rules.max is not None and value > rules.max:
                raise ValueOutOfRangeError(param, value, rules.max,
                                           param_path)

            ######## GENERAL CHECK FOR SET OF AUTHORIZED VALUES
            if rules.values is not None and value not in rules.values:
                raise UnauthorizedValueError(param, value, rules.values,
                                             param_path)

            ######## GENERAL CHECK FOR SET OF FORBIDDEN VALUES
            if (rules.forbidden_values is not None
                    and value in rules.forbidden_values):
                raise UnauthorizedValueError(param, value, None, param_path)

    def _check_param_names(self, config: dict[str, Any],
                           all_rules: Mapping[str, _Rules],
                           context: str | None = None) -> None:
        """
        Raises a `BadNameError` if a key in `config` is not recognized.

        Parameters:
         * `config`: the configuration to check.
         * `all_rules`: the rules in which to search for all the param names.
         * `context`: the context to append to the parameter's name in the
           exception's error message. Ignored if `None`.

        Raises:
         * `BadNameError`
        """
        for param in config:
            if param not in all_rules:
                raise BadNameError(param, context)

    def _check_mandatory(self, config: dict[str, Any],
                         all_rules: Mapping[str, _Rules],
                         context: str | None = None) -> None:
        """
        Raises a `MissingMandatoryError` if a mandatory parameter is not
        provided.

        Parameters:
         * `config`: the configuration to check.
         * `all_rules`: the rules in which to search for all the param names.
         * `context`: the context to append to the parameter's name in the
           exception's error message. Ignored if `None`.

        Raises:
         * `MissingMandatoryError`
        """
        for param, rules in all_rules.items():
            if rules.mandatory and param not in config:
                raise MissingMandatoryError(param, context)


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
        if isinstance(rule, str) and rule.startswith(_APPLICATION_PREFIX):
            continue
        if rule not in _RULE_TYPES:
            refuse(f"has an unknown rule, {rule!r}: a key the application "
                   f'adds for itself starts with "{_APPLICATION_PREFIX}"')
        rule_types = _RULE_TYPES[rule]
        if rule_types is not None and param_type not in rule_types:
            refuse(f'has the rule "{rule}", which is not for the type '
                   f"{param_type.__name__}")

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

    ######## ITEMS OF A LIST, PARAMETERS INSIDE A DICTIONARY
    item_type = None
    content = None
    if "content" in rules:
        described = rules["content"]
        if param_type is dict:
            content = _compile(described, where)
        elif isinstance(described, Mapping):
            # The rules of the items of a list: dictionaries, and the rules
            # of their keys if they have any
            items = f"{where}[]"
            for rule in described:
                if rule not in ("type", "content") and not (
                        isinstance(rule, str)
                        and rule.startswith(_APPLICATION_PREFIX)):
                    raise MetadataError(
                        f'"{items}" has the rule {rule!r}: the items of a '
                        'list take "type" and "content" only')
            if described.get("type") is not dict:
                raise MetadataError(
                    f'"{items}" is described by rules and is not of type '
                    "dict: a list holds values of one simple type, or "
                    "dictionaries")
            item_type = dict
            if "content" in described:
                content = _compile(described["content"], items)
        elif any(described is json_type for json_type in _TYPES):
            item_type = described
        else:
            refuse('has a "content" that is neither a type of JSON nor the '
                   "rules of dictionaries")

    return _Rules(
        type=param_type, mandatory=mandatory, label=rules.get("label"),
        check=rules.get("check"), values=values,
        forbidden_values=forbidden_values, size=size, min_size=min_size,
        max_size=max_size, pattern=pattern, min=minimum, max=maximum,
        item_type=item_type, content=content)


def _refuse_constant(name: str) -> NoReturn:
    """
    Refuses the numbers the JSON reader of Python takes and JSON does not
    hold: `NaN`, `Infinity` and `-Infinity`.

    Raises:
     * `ValueError`
    """
    raise ValueError(f"{name} is not a number of JSON")


def _refuse_non_finite(param: str, value: Any) -> None:
    """
    Raises a `BadValueTypeError` if a value is, or holds at any depth, a
    number JSON cannot hold: not a number, or an infinite one. It would pass
    every bound, and could not be written to a file.

    Parameters:
     * `param`: the parameter the value is given to
     * `value`: the value
    """
    if isinstance(value, float):
        if not math.isfinite(value):
            raise BadValueTypeError(param, value, "a finite number", "")
    elif isinstance(value, (list, tuple)):
        for item in value:
            _refuse_non_finite(param, item)
    elif isinstance(value, dict):
        for item in value.values():
            _refuse_non_finite(param, item)


def _write_atomically(path: _FilePath, text: str) -> None:
    """
    Writes a text to a file, which holds afterwards either the whole text
    or what it held before, never a part of the text: the text is written to
    a file beside it, which then takes its place.

    Parameters:
     * `path`: the file. When it is a symbolic link, the file it leads to
       is written and the link stays
     * `text`: the text, written as UTF-8

    Raises:
     * `OSError` if the file cannot be written; nothing is then left beside
       it.
    """
    target = os.path.realpath(path)
    temporary = target + ".tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as f:
            f.write(text)
            # On the disk before it takes the place of the file: a system
            # that stops right after would otherwise leave an empty file
            f.flush()
            os.fsync(f.fileno())
        # The file that takes the place of another one keeps its rights
        if os.path.exists(target):
            shutil.copymode(target, temporary)
        os.replace(temporary, target)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(temporary)
        raise


################################################################################
################################## Exceptions ##################################

class ConfigError(Exception):
    """Base class of the errors of a configuration: what its file, or the
       values given to it, hold wrong"""

class BadNameError(ConfigError):
    """Raised when a param name is not defined in the metadata"""
    def __init__(self, param: str, context: str | None = "") -> None:
        message = f'Parameter error: unknown name "{param}"'
        if context:
            message += f' in "{context}"'
        super().__init__(message)

class BadValueTypeError(ConfigError):
    """Raised when a param value type is wrong"""
    def __init__(self, param: str, value: Any, expected_type: Any,
                 context: str | None = "") -> None:
        source = f'"{param}"'
        if context:
            source += f' in "{context}"'
        if isinstance(expected_type, type):
            expected_type_name = expected_type.__name__
        else:
            expected_type_name = str(expected_type)

        # Null is told as a file writes it
        shown = "null" if value is None else f'"{value}"'
        super().__init__(
            f'Type error on {source}: wrong value ({shown}, expecting '
            f'{expected_type_name})')

class MissingMandatoryError(ConfigError):
    """Raised when a mandatory param is missing"""
    def __init__(self, param: str, context: str | None = None) -> None:
        message = f'Parameter error: missing mandatory "{param}"'
        if context:
            message += f' in "{context}"'
        super().__init__(message)

class ValueOutOfRangeError(ConfigError):
    """Raised when a param digital value is out of range"""
    def __init__(self, param: str, value: Any, bound: Any,
                 context: str | None = "") -> None:
        source = f'"{param}"'
        if context:
            source += f' in "{context}"'
        if value < bound:
            message = f'Value error on {source}: wrong value ("{value}"'\
                       +f', expecting greater or equal to {bound})'
        else:
            message = f'Value error on {source}: wrong value ("{value}"'\
                       +f', expecting lower or equal to {bound})'
        super().__init__(message)

class UnauthorizedValueError(ConfigError):
    """Raised when a param value is not in the set of authorized values
       or is in the set of forbidden values"""
    def __init__(self, param: str, value: Any, authorized_values: Any,
                 context: str | None = "") -> None:
        source = f'"{param}"'
        if context:
            source += f' in "{context}"'

        if authorized_values:
            message = f'Value error on {source}: wrong value ("{value}"'\
                     +f', expecting one of {authorized_values})'
        else:
            message = f'Value error on {source}: "{value}" in list'\
                      +' of forbidden values'

        super().__init__(message)

class BadSequenceSizeError(ConfigError):
    """Raised when a sequence param size is wrong"""
    def __init__(self, param: str, size: int, expected_size: int,
                 expected_msg: str, context: str | None = "") -> None:
        source = f'"{param}"'
        if context:
            source += f' in "{context}"'
        message = f'Size error on {source}:'\
                 +f' {size} {expected_msg} {expected_size}'
        super().__init__(message)

class RegexMismatchError(ConfigError):
    """Raised when a string doesn't match a RegEx"""
    def __init__(self, param: str, regex: str,
                 context: str | None = "") -> None:
        source = f'"{param}"'
        if context:
            source += f' in "{context}"'
        message = f'RegEx error on {source}:'\
                 +f' does not match {regex}'
        super().__init__(message)

class BadJsonError(ConfigError):
    """Raised when a configuration file, or text, is not JSON"""
    def __init__(self, file_path: _FilePath | None,
                 error: Exception) -> None:
        if isinstance(error, json.JSONDecodeError):
            message = f"line {error.lineno}: {error.msg}"
            if file_path is not None:
                message = f"{file_path}, {message}"
        else:
            message = str(error)
            if file_path is not None:
                message = f"{file_path}: {message}"
        super().__init__(message)

class NotAnObjectError(ConfigError):
    """Raised when a configuration is not a JSON object, which holds its
       parameters by their names"""
    def __init__(self, config: Any) -> None:
        # Told as it is written in the file, and cut short: a list may be long
        written = json.dumps(config)
        if len(written) > 40:
            written = written[:40] + "..."
        super().__init__("Type error: wrong value "
                         f'("{written}", expecting a JSON object)')

class MetadataError(Exception):
    """Raised when the metadata given to a configuration are wrong. It is an
       error of the program that declares them, not of a configuration: it
       is no `ConfigError`"""

class UnknownParamError(LookupError):
    """Raised when reading or writing a param that is not in the metadata.
       It is an error of the program that asks for it, not of a
       configuration: it is no `ConfigError`"""
    def __init__(self, file_path: _FilePath | None, param: str) -> None:
        source = f" in {file_path}" if file_path else ""
        message = "Param error"+source+": \""+str(param)\
                 +"\" is not a valid option"
        super().__init__(message)
