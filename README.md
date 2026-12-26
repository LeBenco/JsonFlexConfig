<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/LeBenco/JsonFlexConfig/main/docs/logo-dark.svg">
    <img width="200" alt="JsonFlexConfig" src="https://raw.githubusercontent.com/LeBenco/JsonFlexConfig/main/docs/logo.svg">
  </picture>
</p>

# JsonFlexConfig

[![Tests](https://github.com/LeBenco/JsonFlexConfig/actions/workflows/tests.yml/badge.svg)](https://github.com/LeBenco/JsonFlexConfig/actions/workflows/tests.yml)

A user-friendly JSON configuration manager for Python: the parameters of a
configuration and their rules are declared in one Python dictionary, the
configuration is read from a JSON file and checked against them, and its
values can be read, changed and saved.

It sits at the sweet spot between the tools shipped with Python, such as `json`
or `ConfigParser`, and advanced libraries, such as Pydantic Settings or Hydra:
more validation than the former, simpler to use than the latter, and no
dependency.

**[Read the documentation](https://lebenco.github.io/JsonFlexConfig/json_flex_config.html)**:
every rule, method and error.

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

Nothing is written to the file until `save` is called.

## Why JsonFlexConfig

More advanced configuration management libraries such as
[Pydantic Settings](https://pydantic.dev/docs/validation/latest/concepts/pydantic_settings/)
or [Hydra](https://hydra.cc/) excel in supporting features like custom
validators or a variety of sources, which can be particularly useful in complex
scenarios. But the user often has to deal with a complexity that the tool should
have taken on, which goes against
[Tesler's law](https://lawsofux.com/teslers-law/). For example, even common
checks, such as bounds or regular expressions, may have to be implemented by the
user, and so may undoing changes or saving them without any risk for the file.
Simple cases have a cost too: checking a single parameter from a flat file may
take a class and a method to override, or a class to register and a function to
decorate.

*JsonFlexConfig* offers a sophisticated level of
validation, well beyond that of the tools shipped with Python, such as `json` or
`ConfigParser`: types, bounds, sizes, regular expressions, authorized values,
parameters nested to any depth or taking several forms. It is limited to the
JSON format and to these standard rules, but needs nothing more to be robust:
types are strict, changes can be discarded, and the file is left intact if
saving fails.

Simple cases, though, stay simple. What you write follows
[progressive disclosure](https://www.nngroup.com/articles/progressive-disclosure/):
you only meet a rule when you need it, and the complexity of use stays
proportional to the complexity of the goal. What you run
[fails fast](https://martinfowler.com/ieeeSoftware/failFast.pdf): contradictory
rules are refused when they are declared, a wrong file when it is loaded, and a
wrong value when it is set. With the quick start above, loading
`{"langage": "fr", "columns": 40}` does not silently fall back on the default
language, and tells both errors at once:

```
Parameter error: unknown name "langage"
Value error on "columns": wrong value ("40", expecting lower or equal to 12)
```

*JsonFlexConfig* is thus a practical choice for many applications, with a concise
and highly readable declaration of the rules within a single Python dictionary,
no dependency, and no file in (yet) another format. In practice, a type is
enough to start:

```python
"columns": {"type": int}
```

Bounds and a default value are added beside it:

```python
"columns": {"type": int, "min": 1, "max": 12, "default": 6}
```

And if the parameter must also accept a keyword, it takes two forms:

```python
"columns": {
    "cases": {
        "count": {"type": int, "min": 1, "max": 12},
        "keyword": {"type": str, "values": ["auto"]}
    },
    "default": "auto"
}
```

However complex one parameter becomes, the others stay as simple as they were.

## Reading, changing and saving

On the first launch there is no file yet: start from an empty configuration,
where every parameter has its default value.

```python
try:
    config.load_file("settings.json")
except FileNotFoundError:
    config.load_config({})
except ConfigError as error:
    for one in error.errors:
        print(one.param, one.context, one)
```

If some parameters are mandatory, give their values in place of `{}`: an empty
configuration is refused.

Each error tells the parameter it is about (`param`) and what holds it
(`context`, `"lists[2]"` for example), so that an application can show it in
the right place.

```python
config.set_value("columns", 4)  # checked at once, kept in memory
config.discard_changes()        # back to the values last loaded or saved
config.unset_value("columns")   # back to the default, left out of the file
config.save("settings.json")
```

`get_value` returns a copy: only `set_value` changes the configuration, and it
always checks the value. `save` writes a new file beside the old one, then puts
it in its place: the old file stays whole if writing fails.

## A longer example

Here is an example that creates metadata, loads a configuration file using
the defined structure, and manipulates parameter values:
```python
from json_flex_config import JsonFlexConfig

metadata = {
    "database_path" : {
        "type": str,
        "mandatory": True,
        "label": "Path to the database",
        "custom": {"ui": "DirPicker"} # read by the application only
    },
    "lists": {
        "type": list,
        "items": {
            "type": dict,
            "params": {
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
        "label": "Application language",
        "default": "en",
        "values":["en", "fr"],
        "custom": {"ui": "Select"} # read by the application only
    },
    "colors" :{
        "type": dict,
        "params": {
            "back": {
                "type": dict,
                "params": {
                    "window": {
                        "type": list,
                        "size": 3,
                        "items": int,
                        "mandatory": True
                    },
                    "overlay": {
                        "type": list,
                        "size": 4,
                        "items": int
                    }
                }
            }
        }
    }
}

manager = JsonFlexConfig(metadata)
manager.load_file("config.json")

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
     * `"window"`: a mandatory list of three `int`
     * `"overlay"`: an optional list of four `int`

Applying this code to a file `config.json` that holds:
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
            "window": [255, 255, 255]
        }
    }
}
```

displays:
```
./db
```

and sets the parameter `ui_language` to `"fr"`: the file is changed when
`save` is called. But the file is refused if the third item of `lists` is
written without its `mode`:
```json
{
    "name": "MCU",
    "query": "1542"
}
```

According to the metadata, `mode` is mandatory: loading the file raises a
`MissingMandatoryError` with message: `Parameter error: missing
mandatory "mode" in "lists[2]"`.

## Lists, free keys and cases

The items of a list take the rules of their type, and so do the values of a
dictionary whose keys are free. A parameter whose value takes several forms
gives each form as a case:

```python
metadata = {
    # Three whole numbers, each from 0 to 255
    "colour": {
        "type": list,
        "size": 3,
        "items": {"type": int, "min": 0, "max": 255}
    },
    # Any key, each with a whole number that is not negative
    "sizes": {
        "type": dict,
        "items": {"type": int, "min": 0}
    },
    # A number of pixels, or a keyword
    "width": {
        "cases": {
            "pixels": {"type": int, "min": 0},
            "keyword": {"type": str, "values": ["auto", "fill"]}
        },
        "default": "auto"
    }
}
```

An error names the place of what is wrong: `{"colour": [0, 300, 0]}` raises
a `ValueOutOfRangeError` with message `Value error on "colour[1]": wrong
value ("300", expecting lower or equal to 255)`.

## Rules at a glance

| For | Rules |
|---|---|
| Every parameter | `type` or `cases`, `mandatory`, `default`, `values`, `forbidden_values`, `label`, `custom` |
| Numbers | `min`, `max` |
| Strings | `size`, `min_size`, `max_size`, `regex` |
| Lists | `size`, `min_size`, `max_size`, `items` |
| Dictionaries | `params` (named keys) or `items` (free keys) |

Parameters can be nested to any depth. The rules themselves are checked when
the object is built: a misspelt rule is refused, not ignored.

`"values"` can also be a dictionary: its keys are the authorized values, and
what each is mapped to is left to the application, such as the name to display
for it.

`"custom"` holds what the application adds for itself, and the library does not
read it. It can specify a widget type and its attributes, for example, in order
to automate the creation of the corresponding widget.

## Documentation

The reference of the library, with the rules a parameter may be given, the
methods of a configuration and its exceptions, is at
<https://lebenco.github.io/JsonFlexConfig/json_flex_config.html>. It is made from the docstrings
of the code: `help(json_flex_config.JsonFlexConfig)` shows the same.

## License

JsonFlexConfig is released under the MIT License: see `LICENSE`.
