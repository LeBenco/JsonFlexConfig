"""
The exceptions of JsonFlexConfig: the errors of a configuration, which are
all `ConfigError`, and the errors of the program that uses the library.
"""

import json
import math
import os
from collections.abc import Mapping, Sequence
from typing import Any

## A file, as `open` takes it
_FilePath = str | os.PathLike[str]
## The characters that end a line, each with what it is told as in the
#  message of an error: as it is written in a text of Python
_LINE_BREAKS = {ord(character): repr(character)[1:-1]
                for character in "\n\r\v\f\x1c\x1d\x1e\x85\u2028\u2029"}


def _told(value: Any) -> str:
    """
    A value, as the message of an error tells it. Python refuses to write a
    whole number of more digits than its limit: it is told as such.
    """
    try:
        return str(value)
    except ValueError:
        return "a whole number too long to be told"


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
        # An error is told on one line, whatever the configuration holds: a
        # value, or a name, that breaks the line would make two errors of
        # one where the errors are told one per line. It is told in a text
        # that can be written: half a character is told by its code
        super().__init__(message.translate(_LINE_BREAKS)
                         .encode("utf-8", "backslashreplace").decode("utf-8"))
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
        super().__init__()
        # The only line breaks of the message are those between the errors
        self.args = ("\n".join(str(error) for error in errors),)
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
        shown = "null" if value is None else f'"{_told(value)}"'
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
            message = f'Value error on {source}: wrong value ("{_told(value)}"'\
                       +f', expecting greater or equal to {bound})'
        else:
            message = f'Value error on {source}: wrong value ("{_told(value)}"'\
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
        elif authorized_values is not None:
            message = f'Value error on {source}: wrong value ("{_told(value)}"'\
                     +f', expecting one of {authorized_values})'
        else:
            message = f'Value error on {source}: "{_told(value)}" in list'\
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

class CaseMismatchError(ConfigError):
    """Raised when a value follows none of the cases of its parameter, and
       could have been written for several of them: nothing tells which
       one. `cases` gives, by the name of each of these cases, the errors
       that keep the value from following it, as a tuple. Its message
       tells them all, on one line"""
    def __init__(self, param: str,
                 cases: Mapping[str, Sequence[ConfigError]],
                 context: str | None = "") -> None:
        source = f'"{param}"'
        if context:
            source += f' in "{context}"'
        told = "; ".join(
            f"{name}: " + " and ".join(str(error) for error in errors)
            for name, errors in cases.items())
        super().__init__(
            f"Case error on {source}: follows none of its cases ({told})",
            param, context)
        self.cases = {name: tuple(errors) for name, errors in cases.items()}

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
        # Told as it is written in the file, and cut short: a list may be
        # long. What is given in place of a dictionary may be anything, and
        # JSON does not write everything
        try:
            written = json.dumps(config)
        except (TypeError, ValueError):
            written = repr(config)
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
