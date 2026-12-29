"""Restricted canonical UTF-8 JSON. No floats, duplicate keys, surrogates or bigint."""
import hashlib
import json

def _check(v, depth=0):
    if depth > 20:
        raise ValueError("nesting limit")
    if v is None or type(v) in (str, bool):
        return
    if type(v) is int and abs(v) <= 9007199254740991:
        return
    if type(v) is list:
        for item in v:
            _check(item, depth + 1)
        return
    if type(v) is dict and all(type(k) is str and k.isascii() for k in v):
        for item in v.values():
            _check(item, depth + 1)
        return
    raise ValueError("outside ALink JSON profile")

def canonical(value):
    _check(value)
    return json.dumps(value, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")

def digest(domain, value):
    return hashlib.sha256(canonical([domain, value])).hexdigest()

def _pairs(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate field")
    return obj

def decode(data):
    if type(data) is bytes:
        data = data.decode("utf-8")
    result = json.loads(data, object_pairs_hook=_pairs)
    canonical(result)
    return result
