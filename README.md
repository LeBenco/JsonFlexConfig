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
        "label": "Interface language",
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
                    "regular": {
                        "type": list,
                        "size": 3,
                        "items": int,
                        "mandatory": True
                    },
                    "transparent": {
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
     * `"regular"`: a mandatory list of three `int`
     * `"transparent"`: an optional list of four `int`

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
            "regular": [255, 255, 255]
        }
    }
}
```

displays:
```
./db
```

and sets the parameter `ui_language` to `"fr"`: the file is changed when
`save` is called. But with this JSON file, it doesn't work:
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

## Documentation

The reference of the library, with the rules a parameter may be given, the
methods of a configuration and its exceptions, is at
<https://lebenco.github.io/JsonFlexConfig/>. It is made from the docstrings
of the code: `help(json_flex_config.JsonFlexConfig)` shows the same.

## License

JsonFlexConfig is released under the MIT License: see `LICENSE`.
