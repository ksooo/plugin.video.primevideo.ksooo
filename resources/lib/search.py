# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""The recent searches, kept in the profile directory."""

from . import addon

HISTORY_FILE = 'searches.json'
HISTORY_SIZE = 20


def recent():
    """Return the recent searches, the newest first."""
    return addon.load_json(addon.profile_path(HISTORY_FILE), [])


def remember(query):
    """Put the query on top of the recent searches."""
    queries = [query] + [known for known in recent() if known != query]
    addon.save_json(addon.profile_path(HISTORY_FILE), queries[:HISTORY_SIZE])


def forget(query):
    """Remove the query from the recent searches."""
    addon.save_json(addon.profile_path(HISTORY_FILE),
                    [known for known in recent() if known != query])
