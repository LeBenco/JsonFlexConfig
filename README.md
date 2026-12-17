# JsonFlexConfig

A user-friendly JSON configuration manager for Python: the parameters of a
configuration and their rules are declared in one Python dictionary, the
configuration is read from a JSON file and checked against them, and its
values can be read, changed and saved.

## Installation

```
pip install json-flex-config
```

JsonFlexConfig requires Python 3.12 or later, and depends on nothing but the
standard library. It is typed.

## Quick start

```python
from json_flex_config import JsonFlexConfig, ConfigError

config = JsonFlexConfig({
    "language": {"type": str, "default": "en", "values": ["en", "fr"]},
    "columns": {"type": int, "min": 1, "max": 12, "default": 6},
})
try:
    config.load_file("settings.json")
except ConfigError as error:
    print(f"settings.json is wrong: {error}")
else:
    config.set_value("columns", 4)
    config.save()
```

## Description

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


## General usage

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

## Common rules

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


## Type-specific rules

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


## Additional metadata

In addition to these rules, the metadata can hold keys of the application's
own, whose names start with `x_`. The library does not read them, whatever
their form, and will never give such a name to a rule, making them useful
for extending this library's functions (for example, specifying widget type
and attributes in order to automate the creation of the corresponding
widget). Any other key the library does not know is refused.


## Reading, changing and saving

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


## Exceptions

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


## Example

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

## License

JsonFlexConfig is released under the MIT License: see `LICENSE`.
