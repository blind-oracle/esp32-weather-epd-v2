# Timezone names to POSIX TZ strings for esp32-weather-epd.
# Copyright (C) 2026  Igor Novgorodov
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

"""Turn the configured timezone into the string the device's C library reads.

The C library on the device has no timezone database: it understands only POSIX
TZ strings such as ``CET-1CEST,M3.5.0,M10.5.0/3`` and silently uses UTC for
anything else, a name such as ``Europe/Zurich`` included. The rule in a POSIX
string covers both standard and daylight saving time, so the device changes
between them on its own.

Every zone file of the timezone database (TZif version 2 and later) ends with
the POSIX string for that zone, so a name is resolved by reading that line on
the build machine: from the system's database, or from the ``tzdata`` package
where the system has none (Windows).
"""

import importlib
import importlib.resources
import os
import re
import zoneinfo

EXAMPLE_NAME = "Europe/Zurich"
EXAMPLE_RULE = "CET-1CEST,M3.5.0,M10.5.0/3"

# Timezone database names: components of letters, digits, "_", "+" and "-",
# separated by "/". No "." is allowed, so a name cannot leave the database.
_NAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_+\-]*(?:/[A-Za-z0-9_+\-]+)*")

# POSIX TZ: std offset [dst [offset] [,start[/time],end[/time]]]
_ABBREVIATION = r"(?:[A-Za-z]{3,}|<[A-Za-z0-9+\-]{3,}>)"
_CLOCK = r"\d{1,3}(?::\d{1,2}(?::\d{1,2})?)?"
_OFFSET = rf"[+\-]?{_CLOCK}"
_DATE = r"(?:M\d{1,2}\.\d\.\d|J\d{1,3}|\d{1,3})"
_TRANSITION = rf"{_DATE}(?:/{_OFFSET})?"
_POSIX_RE = re.compile(
    rf"{_ABBREVIATION}{_OFFSET}"
    rf"(?:{_ABBREVIATION}(?:{_OFFSET})?(?:,{_TRANSITION},{_TRANSITION})?)?"
)


def _system_file(name):
    """Path of the zone file in the system's timezone database, or None."""
    parts = name.split("/")
    for root in zoneinfo.TZPATH:
        directory = os.path.join(root, *parts[:-1])
        # Compare with the directory listing, not with the file system's idea
        # of equality: a name must not validate on a case-insensitive disk and
        # then fail on another machine.
        try:
            if parts[-1] not in os.listdir(directory):
                continue
        except OSError:
            continue
        path = os.path.join(directory, parts[-1])
        if os.path.isfile(path):
            return path
    return None


def _read_zone(name):
    """Contents of the zone file for a database name, or None if unknown."""
    zone = None
    path = _system_file(name)
    if path is not None:
        with open(path, "rb") as handle:
            zone = handle.read()
    else:
        try:
            entry = importlib.resources.files("tzdata.zoneinfo")
        except ModuleNotFoundError:
            return None
        for part in name.split("/"):
            entry = entry / part
        try:
            zone = entry.read_bytes() if entry.is_file() else None
        except OSError:
            return None
    # The database directories also hold tables that are not zones.
    return zone if zone is not None and zone.startswith(b"TZif") else None


def _rule_of(zone):
    """The POSIX TZ string at the end of a zone file, or None if it has none."""
    if zone[4:5] < b"2" or not zone.endswith(b"\n"):
        return None  # version 1, which has no such line
    start = zone.rfind(b"\n", 0, len(zone) - 1)
    if start < 0:
        return None
    return zone[start + 1 : -1].decode("ascii", "replace")


def database_available():
    """Whether timezone names can be resolved on this machine."""
    return _read_zone("UTC") is not None


def is_posix_string(value):
    return _POSIX_RE.fullmatch(value) is not None


def resolve(value):
    """Return the POSIX TZ string for a timezone name or a POSIX TZ string.

    Raises ValueError with a message for the user when the value is neither.
    """
    looks_like_name = _NAME_RE.fullmatch(value) is not None
    if looks_like_name:
        zone = _read_zone(value)
        if zone is not None:
            rule = _rule_of(zone)
            if rule and is_posix_string(rule):
                return rule
            if not is_posix_string(value):
                raise ValueError(
                    f"the timezone database on this machine has no usable rule for '{value}'; "
                    f"write the POSIX TZ string instead, for example {EXAMPLE_RULE}"
                )
    if is_posix_string(value):
        return value
    if looks_like_name and not database_available():
        raise ValueError(
            f"cannot look up the timezone '{value}': this machine has no timezone database. "
            f"Install it with 'pip install tzdata', or write the POSIX TZ string instead, "
            f"for example {EXAMPLE_RULE}"
        )
    raise ValueError(
        f"unknown timezone '{value}': use a timezone database name such as {EXAMPLE_NAME} "
        f"(names are case-sensitive) or a POSIX TZ string such as {EXAMPLE_RULE}"
    )
