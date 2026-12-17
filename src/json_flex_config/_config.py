"""
The class `JsonFlexConfig`: a configuration read from a JSON file, checked
against the rules of its parameters, read, changed and saved.
"""

import contextlib
import copy
import json
import math
import os
import shutil
from collections.abc import Mapping
from typing import Any, NoReturn

from ._errors import (
    BadJsonError, BadNameError, BadSequenceSizeError, BadValueTypeError,
    ConfigError, ConfigErrorGroup, MetadataError, MissingMandatoryError, NotAnObjectError,
    RegexMismatchError, UnauthorizedValueError, UnknownParamError,
    ValueOutOfRangeError, _FilePath)
from ._rules import _Metadata, _Rules, _compile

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
       (`load_text`), or directly from a Python dictionary (`set_config`),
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
    | `"type"` | every parameter, required | `bool`, `int`, `float`, `str`, `list` or `dict` | Type of the value, which must be of exactly this type: a boolean is not an integer. One exception: a whole number is taken for the `float` it stands for. |
    | `"mandatory"` | every parameter | `True` or `False` | If `True`, the parameter has to be in the configuration. |
    | `"default"` | parameters of the first level that are not mandatory | a value that follows the rules of the parameter | Value read when the configuration does not set the parameter. |
    | `"values"` | every parameter | list, tuple or set of values of the type of the parameter, or dictionary | The only values authorized. With a dictionary, its keys: what each is mapped to is at the developer's disposal, like `"label"` (the name to display for the value, for instance). |
    | `"forbidden_values"` | every parameter | list, tuple or set of values of the type of the parameter | Values that are refused. |
    | `"label"` | every parameter | anything | Describes the parameter, at the developer's disposal for display purposes: `get_label` returns it. |
    | `"custom"` | every parameter | dictionary | What the application adds for itself: the library does not read it. See « Additional metadata ». |
    | `"check"` | every parameter | function | A rule of its own, for a value the other rules cannot describe: see below. |
    | `"content"` | `list` | one of the types above, or `{"type": dict, "content": ...}` | Type of every item of the list. For a list of dictionaries, the inner `"content"` holds the rules of their sub-parameters, with the same structure as the metadata. Without `"content"`, the items are not checked. |
    | `"content"` | `dict` | dictionary of rules, by the names of the sub-parameters | Rules of the sub-parameters of the dictionary, with the same structure as the metadata. Without `"content"`, the dictionary is not checked. |
    | `"size"` | `str`, `list` | whole number, zero or more | Number of characters of the string, or of items of the list. Not with `"min_size"` or `"max_size"`. |
    | `"min_size"`, `"max_size"` | `str`, `list` | whole number, zero or more | Smallest and largest number of characters of the string, or of items of the list. |
    | `"regex"` | `str` | regular expression, in the `re` format | The whole string must match it. |
    | `"min"`, `"max"` | `int`, `float` | number | Smallest and largest value. A bound may be an `int` for a `float` parameter, and may be infinite. |

    The `"check"` function is called before the other rules, with the name of
    the parameter, its value and what holds the parameter (its context, such
    as `"lists[2]"`, empty at the first level). It raises a `ConfigError` to
    refuse the value, returns `True` when it has checked the value itself, and
    `False` to leave it to the other rules.

    `null` (`None` in Python) is a value of no type: a configuration that
    sets a parameter to it is refused, at any depth. A parameter that has no
    value is left out, and its default value, if it has one, is read.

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

    In addition to these rules, a parameter can be given what the application
    adds for itself, in a dictionary under the key `"custom"`. The library does
    not read it, whatever it holds, making it useful for extending this
    library's functions (for example, specifying widget type and attributes in
    order to automate the creation of the corresponding widget):
    `"custom": {"widget": "DirPicker"}`. It is not a rule: a value the other
    rules cannot describe is checked by `"check"`. Any key the library does not
    know, outside `"custom"`, is refused: a rule misspelt is told, not left
    aside.


    # Reading, changing and saving

    Once a configuration is loaded (`load_file`, `load_text` or `set_config`):
     * `get_value` returns the value of a parameter, its default value if the
       configuration does not set it, or `None`. What is returned is a copy,
       and a list is returned as a tuple: a value is changed by `set_value`
       only.
     * `set_value` checks a new value against the rules, and keeps it if it
       follows them. Nothing is written to the file yet.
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
     * `BadJsonError`: Raised when a configuration file or text is not JSON.
     * `NotAnObjectError`: Raised when a configuration is not a JSON object.
     * `BadNameError`: Raised when a param name is not defined in the
                       metadata.
     * `BadValueTypeError`: Raised when a value does not match the expected
                            type, which `null` and the numbers JSON does not
                            hold (`NaN`, `Infinity`) never do.
     * `MissingMandatoryError`: Raised when a mandatory param is missing, or
                                when `unset_value` is asked to leave one
                                without a value.
     * `ValueOutOfRangeError`: Raised when a digital param value is out of
                               range.
     * `UnauthorizedValueError`: Raised when a param value is not in the
                                 set of authorized values or is in the set
                                 of forbidden values.
     * `BadSequenceSizeError`: Raised when a sequence param size is wrong
     * `RegexMismatchError`: Raised when a string doesn't match a RegEx.
     * `ConfigErrorGroup`: Raised when a configuration breaks several
                           rules: its message tells every error, one per
                           line.

    Every error of a configuration that has several is told at once: the
    first rule each parameter breaks. The attribute `errors` of a
    `ConfigError` gives them as a tuple, each an exception of the list above:
    the error itself alone when the configuration breaks one rule, and each
    of them for a `ConfigErrorGroup`.

    The message of these exceptions includes the complete path of the
    parameter that triggered the error, along with specific information such as
    expected values or size. Two attributes tell the same apart from the
    message: `param`, the name of the parameter (`None` for an error that is
    about no parameter, such as a file that is not JSON), and `context`, what
    holds this parameter (`"lists[2]"`), empty at the first level. A `"check"`
    rule refuses a value by raising one of them, built with the name of the
    parameter, what is wrong with it, and the context the rule was given.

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
            config = json.loads(text, parse_constant=_refuse_constant)
        except (ValueError, RecursionError) as error:
            raise BadJsonError(path, error) from error
        self.set_config(config)

    def set_config(self, config: dict[str, Any]) -> None:
        """
        Takes a dictionary for the configuration, as a JSON reader would
        have made it. The changes made before cannot be discarded any more,
        and the configuration comes from no file: `save` must be given one
        afterwards.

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
            raise UnknownParamError(param, self._path)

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
            raise UnknownParamError(param, self._path)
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
            raise UnknownParamError(param, self._path)

        # A copy is kept, for the same reason as in `get_value`: the value
        # given stays the caller's, who may change it afterwards
        new_config = config.copy()
        new_config[param] = copy.deepcopy(value)
        self._check(new_config, self._rules)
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
                               "load_text or set_config must be called first")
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
            default = {param: copy.deepcopy(rules["default"])}
            try:
                self._check(default, {param: self._rules[param]})
            except ConfigError as error:
                wrong.append(str(error))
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
        # The numbers JSON does not hold are looked for in a configuration
        # that follows its rules: one that does not is told wrong already
        if not errors:
            for param, value in config.items():
                try:
                    _refuse_non_finite(param, value)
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
                self._check_param(param, config, all_rules[param],
                                  param_path, errors)
            except ConfigError as error:
                errors.append(error)

    def _check_param(self, param: str, config: dict[str, Any], rules: _Rules,
                     param_path: str, errors: list[ConfigError]) -> None:
        """
        Checks the value of one parameter against its rules, down to the
        parameters inside it.

        Parameters:
         * `param`: the name of the parameter
         * `config`: what holds the parameter. A whole number given for a
           decimal is replaced in it by that decimal.
         * `rules`: the rules of the parameter
         * `param_path`: the path of what holds the parameter
         * `errors`: where the errors of the parameters inside this one are
           added

        Raises: the `ConfigError` of the first rule the value breaks.
        """
        value = config[param]

        ######## NULL, A VALUE OF NO TYPE
        # Refused before the rule of its own of the parameter, which
        # is written for values
        if value is None:
            raise BadValueTypeError(param, None, rules.type, param_path)

        ######## RULE OF ITS OWN, WHICH MAY STAND FOR THE OTHERS
        if (rules.check is not None
                and rules.check(param, value, param_path)):
            return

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
                                       f"{full_param}[{index}]", errors)
        elif rules.content is not None:
            self._check_config(value, rules.content, full_param,
                               errors)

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
