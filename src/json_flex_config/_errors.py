"""
The exceptions of JsonFlexConfig: the errors of a configuration, which are
all `ConfigError`, and the errors of the program that uses the library.
"""

import json
import math
import os
from collections.abc import Sequence
from typing import Any

## A file, as `open` takes it
_FilePath = str | os.PathLike[str]


################################################################################
################################## Exceptions ##################################

class ConfigError(Exception):
    """Base class of the errors of a configuration: what its file, or the
       values given to it, hold wrong.

       Attributes:
        * `param`: the name of the parameter the error is about, `None`
          for an error that is about none (a file that is not JSON)
        * `context`: what holds this parameter, as the message tells it
          (`"lists[2]"`), empty for a parameter of the first level
        * `errors`: the errors this one tells, as a tuple: itself alone,
          or each error of a configuration that has several (see
          `ConfigErrorGroup`)"""
    def __init__(self, message: str = "", param: str | None = None,
                 context: str | None = "") -> None:
        super().__init__(message)
        self.param = param
        self.context = context or ""

    @property
    def errors(self) -> "tuple[ConfigError, ...]":
        return (self,)

class ConfigErrorGroup(ConfigError):
    """Raised when a configuration breaks several rules. It holds the error
       of each in `errors`, and its message tells them all, one per line.
       It is about no parameter in particular: its `param` is `None`"""
    def __init__(self, errors: Sequence[ConfigError]) -> None:
        super().__init__("\n".join(str(error) for error in errors))
        self._errors = tuple(errors)

    @property
    def errors(self) -> tuple[ConfigError, ...]:
        return self._errors

class BadNameError(ConfigError):
    """Raised when a param name is not defined in the metadata"""
    def __init__(self, param: str, context: str | None = "") -> None:
        message = f'Parameter error: unknown name "{param}"'
        if context:
            message += f' in "{context}"'
        super().__init__(message, param, context)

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
            f'{expected_type_name})', param, context)

class MissingMandatoryError(ConfigError):
    """Raised when a mandatory param is missing"""
    def __init__(self, param: str, context: str | None = "") -> None:
        message = f'Parameter error: missing mandatory "{param}"'
        if context:
            message += f' in "{context}"'
        super().__init__(message, param, context)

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
        super().__init__(message, param, context)

class UnauthorizedValueError(ConfigError):
    """Raised when a param value is not in the set of authorized values,
       is in the set of forbidden values, or is a number JSON does not hold
       (`NaN`, `Infinity`)"""
    def __init__(self, param: str, value: Any, authorized_values: Any,
                 context: str | None = "") -> None:
        source = f'"{param}"'
        if context:
            source += f' in "{context}"'

        if isinstance(value, float) and not math.isfinite(value):
            message = f'Value error on {source}: "{value}" is not a number'\
                      +' JSON holds'
        elif authorized_values:
            message = f'Value error on {source}: wrong value ("{value}"'\
                     +f', expecting one of {authorized_values})'
        else:
            message = f'Value error on {source}: "{value}" in list'\
                      +' of forbidden values'

        super().__init__(message, param, context)

class BadSequenceSizeError(ConfigError):
    """Raised when a sequence param size is wrong"""
    def __init__(self, param: str, size: int, expected_size: int,
                 expected_msg: str, context: str | None = "") -> None:
        source = f'"{param}"'
        if context:
            source += f' in "{context}"'
        message = f'Size error on {source}:'\
                 +f' {size} {expected_msg} {expected_size}'
        super().__init__(message, param, context)

class RegexMismatchError(ConfigError):
    """Raised when a string doesn't match a RegEx"""
    def __init__(self, param: str, regex: str,
                 context: str | None = "") -> None:
        source = f'"{param}"'
        if context:
            source += f' in "{context}"'
        message = f'RegEx error on {source}:'\
                 +f' does not match {regex}'
        super().__init__(message, param, context)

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
    def __init__(self, param: str,
                 file_path: _FilePath | None = None) -> None:
        source = f" in {file_path}" if file_path else ""
        super().__init__(
            f'Parameter error{source}: "{param}" is not in the metadata')
