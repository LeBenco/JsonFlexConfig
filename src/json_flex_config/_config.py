"""
The class `JsonFlexConfig`: a configuration read from a JSON file, checked
against the rules of its parameters, read, changed and saved.
"""

import contextlib
import json
import math
import os
import shutil
from collections.abc import Mapping
from typing import Any, NoReturn

from ._errors import (
    BadJsonError, BadNameError, BadSequenceSizeError, BadValueTypeError,
    CaseMismatchError, ConfigError, ConfigErrorGroup, MetadataError,
    MissingMandatoryError, NotAnObjectError,
    RegexMismatchError, UnauthorizedValueError, UnknownParamError,
    ValueOutOfRangeError, _FilePath)
from ._rules import _Metadata, _Rules, _compile, _is_among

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

    Compared with libraries such as Pydantic, _JsonFlexConfig_ handles JSON
    only, and keeps to rules declared in a single, readable Python dictionary:
    no class to write, no file in another format, no dependency.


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
       Open a JSON configuration file with the `JsonFlexConfig` object
       (`load_file`). Alternatively, data can be loaded from a JSON text
       (`load_text`), or directly from a Python dictionary (`load_config`),
       providing it has the same structure as the data a JSON parser would
       create. The JSON file must contain a dictionary where each key is a
       string representing a parameter name, and the corresponding value is
       that parameter's content. The data will be validated according to the
       rules defined in the metadata. If any rule fails validation, an
       exception will be raised.
    4. Access Configuration Data<br>
       Once the data is validated, access its content using the parameter names.

    # Rules

    A `JsonFlexConfig` object requires metadata that describes the expected
    format of the configuration file. This is a dictionary, associating a
    parameter's name to the dictionary of the rules applying to it:

    | Rule | For | Value of the rule | Effect |
    |---|---|---|---|
    | `"type"` | every parameter, required unless it has `"cases"` | `bool`, `int`, `float`, `str`, `list` or `dict` | Type of the value, which must be of exactly this type: a boolean is not an integer. One exception: a whole number is taken for the `float` it stands for. |
    | `"mandatory"` | every parameter | `True` or `False` | If `True`, the parameter has to be in the configuration. |
    | `"default"` | parameters of the first level that are not mandatory | a value that follows the rules of the parameter | Value read when the configuration does not set the parameter. |
    | `"values"` | every parameter | list, tuple or set of values of the type of the parameter, or dictionary | The only values authorized. With a dictionary, its keys: what each is mapped to is at the developer's disposal, like `"label"` (the name to display for the value, for instance). For a list or a dictionary, the whole value is compared, down to what it holds: a boolean is no number there either. |
    | `"forbidden_values"` | every parameter | list, tuple or set of values of the type of the parameter | Values that are refused. |
    | `"label"` | every parameter | anything | Describes the parameter, at the developer's disposal for display purposes: `get_label` returns it. |
    | `"custom"` | every parameter | dictionary | What the application adds for itself: the library does not read it. See « Additional metadata ». |
    | `"items"` | `list`, `dict` | one of the types above, or a dictionary of rules | Rules of every item of the list, or of every value of a dictionary whose keys are free: see « What a list or a dictionary holds ». Without `"items"`, the items of a list are not checked. |
    | `"params"` | `dict` | dictionary of rules, by the names of the sub-parameters | Rules of the sub-parameters of the dictionary, with the same structure as the metadata: no other key is accepted. Not with `"items"`. Without `"params"` nor `"items"`, the dictionary is not checked. |
    | `"cases"` | every parameter, in place of `"type"` | dictionary of rules, by the names of the cases, two at least | The forms the value may take, each with a type and rules of its own: see « Cases ». |
    | `"size"` | `str`, `list` | whole number, zero or more | Number of characters of the string, or of items of the list. Not with `"min_size"` or `"max_size"`. |
    | `"min_size"`, `"max_size"` | `str`, `list` | whole number, zero or more | Smallest and largest number of characters of the string, or of items of the list. |
    | `"regex"` | `str` | regular expression, in the `re` format | The whole string must match it. |
    | `"min"`, `"max"` | `int`, `float` | number | Smallest and largest value. A bound may be an `int` for a `float` parameter, and may be infinite. |

    The rules tell the form of a configuration: what each value is, and what
    it holds. What a value means (a smallest size under a largest one, a
    folder that exists) is checked by the application, once the
    configuration is loaded.


    # What a list or a dictionary holds

    `"items"` gives the rules of what a list holds. A type alone,
    `"items": int`, checks the type of every item. A dictionary of rules
    describes an item as a parameter is described, with every rule of its
    type:

        "colour": {"type": list, "size": 3,
                   "items": {"type": int, "min": 0, "max": 255}}
        "views": {"type": list, "items": {"type": dict, "params": {...}}}
        "grid": {"type": list, "items": {"type": list, "items": float}}

    Given to a dictionary, `"items"` describes the values of a dictionary
    whose keys are free: any text is a key, and every value follows the
    rules.

        "sizes": {"type": dict, "items": {"type": int, "min": 0}}

    A dictionary has either parameters that are named (`"params"`) or keys
    that are free (`"items"`), not both. An item has no name: its rules take
    neither `"mandatory"` nor `"default"`.

    A rule applies to what the dictionary it is written in describes:
    `"values"` beside `"items"` gives the lists that are authorized, and
    `"values"` inside `"items"` the items that are.


    # Cases

    A parameter whose value takes several forms gives each of them as a
    case, in `"cases"`, in place of its type and of the rules of its type:

        "width": {
            "cases": {
                "pixels": {"type": int, "min": 0},
                "keyword": {"type": str, "values": ["auto", "fill"]},
            },
            "default": "auto",
        }

    Each case is described as a value is, with a type and the rules of
    that type; two cases may have the same type. What belongs to the
    parameter whatever its case is written beside `"cases"`, never in a
    case: `"mandatory"`, `"default"` and `"label"`. `"custom"` is given to
    the parameter, to a case, or to both. Nothing else is written beside
    `"cases"`, and a case holds no cases. A parameter with one form is
    written directly: `"cases"` takes two cases at least. `"items"` takes
    cases as well, for a list of several kinds of items.

    A value is accepted as soon as it follows one case. The cases are tried
    in the order they are written in, and the value is read as the first
    case it follows reads it: with a case for whole numbers before one for
    decimals, `1` stays a whole number, and the other way round it is read
    as `1.0`. A case that is tried and not followed leaves nothing.

    A value that follows no case is told by the cases it could have been
    written for, those of its type: none, a `BadValueTypeError` that tells
    the types expected; one, the error of that case, as if the parameter
    had no other; several, a `CaseMismatchError` that tells the errors of
    each under its name.

    Cases that are dictionaries tell which one a value was written for by
    a key that takes values of its own in each of them:

        "fill": {"cases": {
            "linear": {"type": dict, "params": {
                "shape": {"type": str, "mandatory": True,
                          "values": ["linear"]},
                "angle": {"type": float}}},
            "radial": {"type": dict, "params": {
                "shape": {"type": str, "mandatory": True,
                          "values": ["radial"]},
                "radius": {"type": float, "min": 0}}}}}

    With `{"shape": "radial", "radius": -1}`, the error is the one of the
    case `"radial"` alone, `"radius"` out of its bounds: the value of
    `"shape"` leaves no other case. A key tells a case when every case of
    the type of the value gives it `"values"`, and one case only takes
    the value given.

    Cases held in the cases of the same type multiply the work, and the
    message of a value that follows none: keeping them few is up to the
    metadata.

    `null` (`None` in Python) is a value of no type: a configuration that
    sets a parameter to it is refused, at any depth, and so is an item or a
    value that has rules. A parameter that has no value is left out, and its
    default value, if it has one, is read. Only what has no rules may hold
    `null`, the items of a list without `"items"` for instance: there it is
    a value like any other, which tells a place that is given no value in a
    list whose places have a meaning.

    The numbers Python reads and JSON does not hold (`NaN`, `Infinity` and
    `-Infinity`) are always refused, wherever they stand.

    A file is read in one way only: a text where a key is written twice in
    the same object is refused, since nothing says which of its two values
    was meant.

    A configuration holds what a JSON file holds, and nothing else: null, a
    boolean, a number, a text, a list of these and a dictionary of these
    whose keys are texts. Whatever else a program gives (`load_config`,
    `set_value`) is refused, wherever the rules look at nothing: a tuple, a
    set, bytes, an object, a key that is no text, a list that holds itself.
    It could not be saved, or would be read back from the file as another
    value than the one given. So is a text that holds half of a character
    written as two codes (`"\\ud83d"` alone, an emoji cut in two), in a
    file as well: Python reads it and cannot write it.

    Important note: the metadata are read once, when the object is built, and
    changing them afterwards changes nothing. A `MetadataError` is raised then
    if they could not be applied as they read:
     * a rule the library does not know, a misspelt one for instance;
     * a rule whose value is not what the rule takes: a `"regex"` that is not
       a regular expression, a negative `"size"`, a `"type"` that is not one of
       JSON, authorized or forbidden values that are not of the type of the
       parameter;
     * a rule that is not for the type of its parameter, such as `"min"` for a
       string, or not for its place, such as `"mandatory"` for the items of
       a list or `"default"` in a case;
     * rules that no value can follow together: a `"min"` greater than a
       `"max"`, a `"size"` with a `"min_size"`, a value at the same time
       authorized and forbidden, a mandatory parameter with a default value;
     * a dictionary given both `"params"` and `"items"`, a rule of a type
       written beside `"cases"`, fewer than two cases;
     * a default value that breaks the rules of its parameter, or one given to
       a parameter nested in another.

    What cannot be told this way remains up to the user, for example a string
    size incompatible with a RegEx.


    # Additional metadata

    In addition to these rules, a parameter can be given what the application
    adds for itself, in a dictionary under the key `"custom"`. The library does
    not read it, whatever it holds, making it useful for extending this
    library's functions (for example, specifying widget type and attributes in
    order to automate the creation of the corresponding widget):
    `"custom": {"widget": "DirPicker"}`. It is not a rule. Any key the
    library does not know, outside `"custom"`, is refused: a rule misspelt is
    told, not left aside.


    # Reading, changing and saving

    Once a configuration is loaded (`load_file`, `load_text` or `load_config`):
     * `get_value` returns the value of a parameter, its default value if the
       configuration does not set it, or `None`. What is returned is a copy,
       which `set_value` takes back as it is: changing it changes nothing to
       the configuration, a value is changed by `set_value` only.
     * `set_value` checks a new value against the rules, and keeps it if it
       follows them. Nothing is written to the file yet. Whatever
       `get_value` gave is taken back: `None`, which it gives for a
       parameter that has no value, leaves the parameter without one.
     * `unset_value` leaves a parameter without a value: its default value, if
       it has one, is read from then on. A mandatory parameter cannot be left
       without a value: a `MissingMandatoryError` is raised.
     * `save` writes the configuration to its file, or to another one. The
       file is replaced at once: if writing fails, it holds what it held
       before (the folder of the file must be writable). Characters are
       written as they are, in UTF-8.
     * `discard_changes` comes back to the values last loaded or saved.
     * `get_config` returns a copy of the whole configuration, `get_label`
       the label of a parameter, and `get_metadata` the metadata.


    # Exceptions

    When loading a configuration, or setting or unsetting a value, the following
    exceptions can be raised in case of invalid configuration data. All of them
    are `ConfigError`:
     * `BadJsonError`: Raised when a configuration file or text is not
                       JSON, is not written in UTF-8, or writes a key
                       twice in the same object.
     * `NotAnObjectError`: Raised when a configuration is not a JSON object.
     * `BadNameError`: Raised when a param name is not defined in the
                       metadata.
     * `BadValueTypeError`: Raised when a value does not match the expected
                            type, which `null` never does, or is not a
                            value JSON holds.
     * `MissingMandatoryError`: Raised when a mandatory param is missing, or
                                when `unset_value` is asked to leave one
                                without a value.
     * `ValueOutOfRangeError`: Raised when a digital param value is out of
                               range.
     * `UnauthorizedValueError`: Raised when a param value is not in the
                                 set of authorized values, is in the set of
                                 forbidden values, or is a number JSON does
                                 not hold (`NaN`, `Infinity`).
     * `BadSequenceSizeError`: Raised when a sequence param size is wrong
     * `RegexMismatchError`: Raised when a string doesn't match a RegEx.
     * `CaseMismatchError`: Raised when a value follows none of the cases
                            of its param, and could have been written for
                            several: its attribute `cases` gives the
                            errors of each, by the names of the cases.
     * `ConfigErrorGroup`: Raised when a configuration breaks several
                           rules: its message tells every error, one per
                           line.

    Every error of a configuration that has several is told at once: the
    first rule each parameter breaks. A list, or a dictionary whose keys
    are free, tells one error: the first item that breaks a rule. Each
    error is told on one line, whatever the configuration holds: a line
    break in a value is told as `\\n`. The attribute `errors` of a
    `ConfigError` gives them as a tuple, each an exception of the list above:
    the error itself alone when the configuration breaks one rule, and each
    of them for a `ConfigErrorGroup`.

    The message of these exceptions includes the complete path of the
    parameter that triggered the error, along with specific information such as
    expected values or size. Two attributes tell the same apart from the
    message: `param`, the name of the parameter (`None` for an error that is
    about no parameter, such as a file that is not JSON), and `context`, what
    holds this parameter (`"lists[2]"`), empty at the first level. An item of
    a list is named by its list and its place, `"colour[2]"`, and held by
    what holds the list; a value of a dictionary whose keys are free is
    named by its key, and held by the dictionary.

    Three other exceptions tell an error of the program, not of a
    configuration, and are no `ConfigError`:
     * `MetadataError`: Raised when the object is built with wrong metadata.
     * `UnknownParamError` (a `LookupError`): Raised when reading or setting
       a param that is not in the metadata.
     * `RuntimeError`: Raised when a configuration is used before one is
       loaded.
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
        try:
            self._rules = _compile(metadata, "")
        except RecursionError:
            raise MetadataError(
                "The rules hold themselves, or are held in one another "
                "deeper than they can be read") from None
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
        try:
            with open(path, "r", encoding="utf-8-sig") as f:
                text = f.read()
        except UnicodeDecodeError as error:
            # A file in another encoding is no JSON, which is UTF-8: told
            # with its file, as a text that is not JSON
            raise BadJsonError(path, error) from error
        self._load(text, path)
        self._path = path

    def load_text(self, text: str) -> None:
        """
        Loads the configuration a JSON text holds. It comes from no file:
        `save` must be given one afterwards.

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
            config = json.loads(text, parse_constant=_refuse_constant,
                                object_pairs_hook=_refuse_key_twice)
        except (ValueError, RecursionError) as error:
            raise BadJsonError(path, error) from error
        # Values held in one another deeper than they are followed when
        # they are copied and checked, which is less deep than the JSON
        # reader of Python follows: told with the file
        try:
            self._take(config)
        except RecursionError as error:
            raise BadJsonError(path, error) from error

    def load_config(self, config: dict[str, Any]) -> None:
        """
        Takes a dictionary for the configuration, as a JSON reader would
        have made it. The changes made before cannot be discarded any more,
        and the configuration comes from no file: `save` must be given one
        afterwards.

        Raises:
         * A `ConfigError` if the configuration breaks a rule, or holds what
           a JSON file does not. The configuration held before, if any, is
           kept.
        """
        try:
            self._take(config)
        except RecursionError:
            raise ConfigError(f"Value error: {_TOO_DEEP}") from None

    def _take(self, config: Any) -> None:
        """
        Checks what is given for a configuration, and takes it for the
        configuration: see `load_config`.

        Raises:
         * A `ConfigError`
         * `RecursionError` for values held in one another deeper than
           they are followed, or that hold themselves
        """
        # A file may hold any value of JSON: the rules are those of an
        # object. Told before the copy: what is given may be anything
        if not isinstance(config, dict):
            raise NotAnObjectError(config)
        # A copy is checked and kept: the dictionary given stays the
        # caller's, who may change it afterwards, and the checks change what
        # they read (a whole number becomes the decimal it stands for)
        config = {param: _copy_json(value) for param, value in config.items()}
        self._check(config, self._rules)
        self._config = config
        self._previous = None
        # The configuration held comes from no file any more: the one of a
        # configuration loaded before is not written over with this one.
        # `load_file` gives the file it read once the configuration is taken
        self._path = None

    def get_config(self) -> dict[str, Any]:
        """
        Returns a copy of the whole configuration, as it would be saved:
        without the default values.
        """
        # A copy, as for `get_value`: changed in place, the configuration
        # would escape the checks, and its changes could not be discarded
        return _copy_json(self._loaded())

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

        What is returned is a copy, down to what it holds: changing it
        changes nothing to the configuration, and `set_value` takes it back
        as it is.

        Raises:
         * `UnknownParamError` if the parameter is not in the metadata.
        """
        config = self._loaded()
        if param not in self._rules:
            raise UnknownParamError(param, self._path)

        if param in config:
            value = config[param]
        else:
            value = self._defaults.get(param)

        # What is given is a copy, down to the dicts a list holds: a value
        # changed in place would escape the checks of `set_value`, and
        # `discard_changes` could not take it back
        return _copy_json(value)

    def get_label(self, param: str) -> Any:
        """
        Returns the label of a parameter defined in the metadata, or `None`
        if it has none.

        Raises:
         * `UnknownParamError` if the parameter is not in the metadata.
        """
        if param not in self._rules:
            raise UnknownParamError(param, self._path)
        return self._rules[param].label

    def set_value(self, param: str, value: Any) -> None:
        """
        Sets the value of a parameter. Nothing is written to the file until
        `save` is called, and `discard_changes` takes the value back.

        What `get_value` gives is taken back as it is. `None` among it,
        which is no value: given `None`, the parameter is left without a
        value, as by `unset_value`.

        Raises:
         * `UnknownParamError` if the parameter is not in the metadata.
         * A `ConfigError` if the value breaks a rule, or if `None` is given
           to a mandatory parameter. The configuration is then left
           unchanged.
        """
        config = self._loaded()
        if param not in self._rules:
            raise UnknownParamError(param, self._path)
        if value is None:
            self.unset_value(param)
            return

        # A copy is kept, for the same reason as in `get_value`: the value
        # given stays the caller's, who may change it afterwards
        new_config = config.copy()
        try:
            new_config[param] = _copy_json(value)
            self._check(new_config, self._rules)
        except RecursionError:
            raise ConfigError(f'Value error on "{param}": {_TOO_DEEP}',
                              param) from None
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
            raise UnknownParamError(param, self._path)

        new_config = config.copy()
        new_config.pop(param, None)
        self._check(new_config, self._rules)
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
                               "load_text or load_config must be called first")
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
        wrong = []
        for param, rules in metadata.items():
            if "default" not in rules:
                continue
            # A copy: the checks change what they read, and the metadata
            # stay the caller's, who may change them afterwards
            try:
                default = {param: _copy_json(rules["default"])}
                self._check(default, {param: self._rules[param]})
            except ConfigError as error:
                wrong.append(str(error))
            except RecursionError:
                wrong.append(f'Value error on "{param}": {_TOO_DEEP}')
            else:
                defaults[param] = default[param]
        if wrong:
            raise MetadataError("Wrong default value: " + "\n".join(wrong))
        return defaults

    def _check(self, config: dict[str, Any],
               all_rules: Mapping[str, _Rules]) -> None:
        """
        Checks a whole configuration against the rules of its parameters.

        Parameters:
         * `config`: the configuration. A whole number given for a decimal
           is replaced in it by that decimal.
         * `all_rules`: the rules of its parameters, by their names

        Raises: the `ConfigError` of the rule the configuration breaks, or
        a `ConfigErrorGroup` that holds them all if it breaks several.
        """
        errors: list[ConfigError] = []
        self._check_config(config, all_rules, "", errors)
        # What JSON does not hold is looked for in a configuration that
        # follows its rules: one that does not is told wrong already
        if not errors:
            for param, value in config.items():
                try:
                    _refuse_non_json(param, value)
                except ConfigError as error:
                    errors.append(error)
        if len(errors) == 1:
            raise errors[0]
        if errors:
            raise ConfigErrorGroup(errors)

    def _check_config(self, config: dict[str, Any],
                      all_rules: Mapping[str, _Rules],
                      param_path: str, errors: list[ConfigError]) -> None:
        """
        Recursive function that validates the configuration data against the
        rules defined in the metadata. The function calls itself recursively
        for nested dictionary structures.

        This function performs the following verifications:
         1. Checks for mandatory parameters at the root level
         2. Verifies that all root parameters are defined in the metadata.
         3. Validates each parameter's value against general and specific rules
           in this order:
             a. The cases of the parameter, if it has some: the rules
                below are then those of each case.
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

        Every check that fails adds its exception to `errors`: the first
        rule a parameter breaks is told, and the validation goes on with
        the next parameter.

        Parameters:
         * `config` (`dict`): The content of the configuration. A whole
           number given for a decimal is replaced in it by that decimal.
         * `all_rules`: The rules that applies to the configuration data,
           by the names of the parameters.
         * `param_path` (`str`): The path to the parameter in the
           configuration, used by exceptions for error reporting.
         * `errors`: Where the exceptions of the checks that fail are added.

        Adds to `errors`:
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
        ## Tell the mandatory parameters that are missing
        self._check_mandatory(config, all_rules, param_path, errors)

        ## Tell the parameters that are not in the metadata
        self._check_param_names(config, all_rules, param_path, errors)

        ## Check the value of each parameter that is in the metadata
        for param in config:
            if param not in all_rules:
                continue
            try:
                self._check_value(config, param, all_rules[param], param,
                                  param_path, errors)
            except ConfigError as error:
                errors.append(error)

    def _check_value(self, holder: Any, key: Any, rules: _Rules, param: str,
                     param_path: str, errors: list[ConfigError]) -> None:
        """
        Checks one value against its rules, down to what it holds: the
        value of a parameter, an item of a list, a value of a dictionary
        whose keys are free.

        Parameters:
         * `holder`: what holds the value, a dictionary or a list. A whole
           number given for a decimal is replaced in it by that decimal.
         * `key`: where the value is in `holder`, a key or a place
         * `rules`: the rules of the value
         * `param`: the name the errors tell the value by: the name of a
           parameter, a key, or a list followed by a place (`colour[2]`)
         * `param_path`: the path of what holds the value, or of what
           holds its list
         * `errors`: where the errors of the parameters inside this value
           are added

        Raises: the `ConfigError` of the first rule the value breaks.
        """
        value = holder[key]

        ######## NULL, A VALUE OF NO TYPE
        if value is None:
            raise BadValueTypeError(param, None, _expected_type(rules),
                                    param_path)

        ######## CASES, EACH WITH RULES OF ITS OWN
        if rules.cases is not None:
            self._check_cases(holder, key, rules, param, param_path, errors)
            return

        self._check_typed(holder, key, rules, param, param_path, errors)

    def _check_cases(self, holder: Any, key: Any, rules: _Rules, param: str,
                     param_path: str, errors: list[ConfigError]) -> None:
        """
        Checks a value that has cases: it follows the first case it
        follows, in the order of the cases.

        The cases the value could have been written for are those of its
        type: the others are not tried.

        Each case is tried on a copy of the value, with errors of its own:
        a case the value does not follow leaves nothing, neither a whole
        number read as a decimal nor an error. The copy the value followed
        its case as takes the place of the value.

        Parameters: those of `_check_value`.

        Raises:
         * `BadValueTypeError` when no case is of the type of the value
         * the error of the case, as if the value had no other, when one
           case only is: what is inside the value adds its errors to
           `errors`
         * `CaseMismatchError` when several are
        """
        assert rules.cases is not None
        value = holder[key]
        ## What keeps the value from each case of its type, by the name of
        #  the case: the errors of what is inside the value, and the one of
        #  the value itself if it has one
        failed: dict[str, tuple[list[ConfigError], ConfigError | None]] = {}
        for name, case in rules.cases.items():
            if not _is_of_type(value, case.type):
                continue
            tried = [_copy_json(value)]
            inside: list[ConfigError] = []
            own = None
            try:
                self._check_typed(tried, 0, case, param, param_path, inside)
            except ConfigError as error:
                own = error
            if own is None and not inside:
                holder[key] = tried[0]
                return
            failed[name] = (inside, own)

        if not failed:
            raise BadValueTypeError(param, value, _expected_type(rules),
                                    param_path)
        if len(failed) > 1:
            # The errors of the case the value was written for, when a key
            # of the value tells which one
            written_for = _case_told_by_a_key(
                value, {name: rules.cases[name] for name in failed})
            if written_for is not None:
                failed = {written_for: failed[written_for]}
        if len(failed) == 1:
            (inside, own), = failed.values()
            errors.extend(inside)
            if own is not None:
                raise own
            return
        raise CaseMismatchError(
            param,
            {name: inside + ([own] if own is not None else [])
             for name, (inside, own) in failed.items()},
            param_path)

    def _check_typed(self, holder: Any, key: Any, rules: _Rules, param: str,
                     param_path: str, errors: list[ConfigError]) -> None:
        """
        Checks a value against the type its rules give it, then against
        the rules of that type, down to what the value holds.

        Parameters: those of `_check_value`. The rules have a type: they
        are not those of a value that has cases.

        Raises: the `ConfigError` of the first rule the value breaks.
        """
        value = holder[key]

        ######## GENERAL CHECK FOR TYPE
        # A whole number written for a decimal one (« 1 » for
        # « 1.0 », in a file written by hand) is the decimal it
        # stands for. A boolean is not taken for a number
        if rules.type is float and type(value) is int:
            try:
                value = holder[key] = float(value)
            except OverflowError:
                # A whole number no decimal of Python holds stands for none
                raise BadValueTypeError(param, value, float,
                                        param_path) from None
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

        ######## ITEMS OF A LIST, VALUES AND PARAMETERS OF A DICTIONARY
        full_param = f"{param_path}.{param}" if param_path else param
        if rules.items is not None and rules.type is list:
            # An item is named by its list and its place, and held by what
            # holds its list: the first item that breaks a rule is the
            # error of the list
            for index in range(len(value)):
                self._check_value(value, index, rules.items,
                                  f"{param}[{index}]", param_path, errors)
        elif rules.items is not None:
            # The keys are free, and a value is named by its key. A file
            # holds texts for keys: another key, in a dictionary that was
            # not read from one, would be written as a text and read back
            # as another key than the one given
            for item_key in value:
                if type(item_key) is not str:
                    raise BadValueTypeError(param, item_key, _A_TEXT_KEY,
                                            param_path)
                self._check_value(value, item_key, rules.items, item_key,
                                  full_param, errors)
        elif rules.params is not None:
            self._check_config(value, rules.params, full_param,
                               errors)

        ######## BOUNDS OF A NUMBER
        if rules.min is not None and value < rules.min:
            raise ValueOutOfRangeError(param, value, rules.min,
                                       param_path)
        if rules.max is not None and value > rules.max:
            raise ValueOutOfRangeError(param, value, rules.max,
                                       param_path)

        ######## GENERAL CHECK FOR SET OF AUTHORIZED VALUES
        if rules.values is not None and not _is_among(value, rules.values):
            raise UnauthorizedValueError(param, value, rules.values,
                                         param_path)

        ######## GENERAL CHECK FOR SET OF FORBIDDEN VALUES
        if (rules.forbidden_values is not None
                and _is_among(value, rules.forbidden_values)):
            raise UnauthorizedValueError(param, value, None, param_path)

    def _check_param_names(self, config: dict[str, Any],
                           all_rules: Mapping[str, _Rules],
                           context: str, errors: list[ConfigError]) -> None:
        """
        Adds a `BadNameError` for each key in `config` that is not recognized.

        Parameters:
         * `config`: the configuration to check.
         * `all_rules`: the rules in which to search for all the param names.
         * `context`: the context to append to the parameter's name in the
           exception's error message.
         * `errors`: where the exceptions are added
        """
        for param in config:
            if param not in all_rules:
                errors.append(BadNameError(param, context))

    def _check_mandatory(self, config: dict[str, Any],
                         all_rules: Mapping[str, _Rules],
                         context: str, errors: list[ConfigError]) -> None:
        """
        Adds a `MissingMandatoryError` for each mandatory parameter that is
        not provided.

        Parameters:
         * `config`: the configuration to check.
         * `all_rules`: the rules in which to search for all the param names.
         * `context`: the context to append to the parameter's name in the
           exception's error message.
         * `errors`: where the exceptions are added
        """
        for param, rules in all_rules.items():
            if rules.mandatory and param not in config:
                errors.append(MissingMandatoryError(param, context))




def _case_told_by_a_key(value: Any, cases: Mapping[str, _Rules]) -> str | None:
    """
    Tells the case a value was written for, among cases it follows none
    of, when a key of the value tells it: a key that every one of these
    cases gives the values it takes (`"values"`), and whose value one case
    only takes. The shape of a gradient, for one, « linear » in a case and
    « radial » in another: the value could follow no other case, whatever
    else it holds.

    Parameters:
     * `value`: the value
     * `cases`: the rules of the cases, by their names

    Returns: the name of the case; `None` when no key tells one, or when
    two keys tell two cases.
    """
    if type(value) is not dict:
        return None
    told = set()
    for key, given in value.items():
        taken = [case.params[key].values
                 if case.params is not None and key in case.params else None
                 for case in cases.values()]
        if any(values is None for values in taken):
            continue
        takers = [name for name, values in zip(cases, taken)
                  if _is_among(given, values)]
        if len(takers) == 1:
            told.add(takers[0])
    return told.pop() if len(told) == 1 else None


def _is_of_type(value: Any, expected: type | None) -> bool:
    """
    Whether a value is of a type of JSON, as the rules take it: exactly
    this type, or a whole number where a decimal is expected.
    """
    return type(value) is expected or (expected is float
                                       and type(value) is int)


def _expected_type(rules: _Rules) -> Any:
    """
    The type the rules of a value expect, as an error tells it: its type,
    or the types of its cases, each once and in the order of the cases.
    """
    if rules.cases is None:
        return rules.type
    names = dict.fromkeys(case.type.__name__ for case in rules.cases.values()
                          if case.type is not None)
    return " or ".join(names)


## What tells values that are followed down to no end
_TOO_DEEP = ("values are held in one another too deep to be read, or hold "
             "themselves")


def _copy_json(value: Any) -> Any:
    """
    Copies a value as far as it is JSON: its lists and its dictionaries,
    down to what they hold. Anything else is given back as it is: either
    it cannot be changed (a number, a text), or it is not JSON, and is
    refused before it is kept (see `_refuse_non_json`). What is given to a
    configuration may be anything, and not everything can be copied.

    Raises:
     * `RecursionError` for values held in one another deeper than they
       are followed, or that hold themselves
    """
    kind = type(value)
    if kind is list:
        return [_copy_json(item) for item in value]
    if kind is dict:
        return {key: _copy_json(item) for key, item in value.items()}
    return value


## What an error expects of a key that is no text, of a value JSON does
#  not hold, of a whole number longer than Python writes, and of a text
#  that holds half a character
_A_TEXT_KEY = "a text for every key"
_A_VALUE_OF_JSON = "a value of JSON"
_A_WHOLE_NUMBER_WRITTEN = "a whole number Python can write"
_A_TEXT_WRITTEN = "a text UTF-8 can write"


def _refuse_half_a_character(param: str, text: str) -> None:
    """
    Refuses a text that holds half of a character written as two codes,
    an emoji cut in two for one (`"\\ud83d"` in a JSON text): Python reads
    it, and cannot write it to a file.

    Raises:
     * `BadValueTypeError`
    """
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise BadValueTypeError(param, text, _A_TEXT_WRITTEN, "") from None


def _refuse_key_twice(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """
    Makes the dictionary of an object of a JSON text, and refuses an object
    where a key is written twice: nothing says which of its two values was
    meant. The JSON reader of Python keeps the last one without a word.

    Raises:
     * `ValueError`
    """
    held: dict[str, Any] = {}
    for key, value in pairs:
        if key in held:
            raise ValueError(f'the key "{key}" is written twice in the same '
                             "object")
        held[key] = value
    return held


def _refuse_constant(name: str) -> NoReturn:
    """
    Refuses the numbers the JSON reader of Python takes and JSON does not
    hold: `NaN`, `Infinity` and `-Infinity`.

    Raises:
     * `ValueError`
    """
    raise ValueError(f"{name} is not a number of JSON")


def _refuse_non_json(param: str, value: Any) -> None:
    """
    Refuses a value that is, or holds at any depth, what a JSON file does
    not hold: it could not be saved, or would be read back from the file
    as another value than the one given. The rules look at nothing of
    what a list or a dictionary without rules holds.

    What a file holds is null, a boolean, a number, a text, a list of
    these and a dictionary of these whose keys are texts, each of exactly
    its type: a tuple is read back as a list, a key that is a number as a
    text. A text is one that can be written: not one that holds half a
    character.

    Parameters:
     * `param`: the parameter the value is given to
     * `value`: the value

    Raises:
     * `UnauthorizedValueError` for a number that is not one, or is
       infinite: it would pass every bound
     * `BadValueTypeError` for anything else JSON does not hold
    """
    kind = type(value)
    if kind is float:
        if not math.isfinite(value):
            raise UnauthorizedValueError(param, value, None, "")
    elif kind is int:
        # Python writes no whole number of more digits than its limit
        try:
            str(value)
        except ValueError:
            raise BadValueTypeError(param, value, _A_WHOLE_NUMBER_WRITTEN,
                                    "") from None
    elif kind is list:
        for item in value:
            _refuse_non_json(param, item)
    elif kind is dict:
        for key, item in value.items():
            if type(key) is not str:
                raise BadValueTypeError(param, key, _A_TEXT_KEY, "")
            _refuse_half_a_character(param, key)
            _refuse_non_json(param, item)
    elif kind is str:
        _refuse_half_a_character(param, value)
    elif value is not None and kind is not bool:
        raise BadValueTypeError(param, value, _A_VALUE_OF_JSON, "")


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
