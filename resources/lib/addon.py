# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Thin convenience layer around the Kodi add-on API."""

import functools
import json
import os
import time

import xbmc
import xbmcaddon
import xbmcdrm
import xbmcgui
import xbmcvfs

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo('id')
ADDON_NAME = ADDON.getAddonInfo('name')
ADDON_ICON = ADDON.getAddonInfo('icon')

# Setting identifiers, must match resources/settings.xml.
SETTING_SIGNED_IN = 'signed_in'
SETTING_SKIP = 'skip'
SETTING_SYNC = 'sync'

WIDEVINE_UUID = 'edef8ba9-79d6-4ace-a3c8-27dcd51d21ed'


def localize(string_id):
    """Return the localised string with the given identifier."""
    return ADDON.getLocalizedString(string_id)


def locale():
    """Return Kodi's language and region as locale such as 'de_DE'."""
    language = xbmc.getLanguage(xbmc.ISO_639_1) or 'en'
    region = xbmc.getInfoLabel('System.Locale(iso)') or 'US'
    return '{}_{}'.format(language, region)


@functools.lru_cache(maxsize=None)
def widevine_security_level():
    """Return the security level of the device's Widevine such as 'L1', empty if unknown."""
    session = xbmcdrm.CryptoSession(WIDEVINE_UUID, 'AES/CBC/NoPadding', 'HmacSHA256')
    level = session.GetPropertyString('securityLevel')
    log('Widevine security level: {}'.format(level or 'unknown'))
    return level


def supported_hdr_types():
    """Return the HDR types the display supports as Kodi names them, e.g. 'HDR10'."""
    return [hdr_type.strip() for hdr_type in xbmc.getInfoLabel('System.SupportedHDRTypes').split(',')
            if hdr_type.strip()]


def ask_text(heading):
    """Let the user type a text. Returns it stripped, empty if cancelled."""
    return xbmcgui.Dialog().input(heading).strip()


def confirm(message):
    """Ask a yes/no question and return whether the answer was yes."""
    return xbmcgui.Dialog().yesno(ADDON_NAME, message)


def get_bool_setting(setting_id):
    return ADDON.getSettings().getBool(setting_id)


def get_int_setting(setting_id):
    return ADDON.getSettings().getInt(setting_id)


def media_path(file_name):
    """Return the full path of a file the add-on brings in resources/media."""
    return os.path.join(ADDON.getAddonInfo('path'), 'resources', 'media', file_name)


def set_bool_setting(setting_id, value):
    """Change a boolean setting."""
    ADDON.getSettings().setBool(setting_id, value)


def profile_path(file_name):
    """Return the full path of a file in the add-on's profile directory, creating that."""
    directory = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, file_name)


def temp_path(file_name):
    """Return the full path of a file in the add-on's part of Kodi's temp directory, creating that."""
    directory = xbmcvfs.translatePath('special://temp/{}/'.format(ADDON_ID))
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, file_name)


def cached(file_name, key, max_age_seconds, fetch):
    """Return what fetch() returned for the key, kept in a file of Kodi's temp directory.

    Entries older than max_age_seconds are fetched anew.
    """
    path = temp_path(file_name)
    now = time.time()
    cache = {cached_key: entry for cached_key, entry in load_json(path, {}).items()
             if now - entry['saved_at'] < max_age_seconds}
    if key not in cache:
        cache[key] = {'saved_at': now, 'data': fetch()}
        save_json(path, cache)
    return cache[key]['data']


def load_json(path, default):
    """Return the data kept in the JSON file, or default if there is none."""
    try:
        with open(path, encoding='utf-8') as json_file:
            return json.load(json_file)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    with open(path, 'w', encoding='utf-8') as json_file:
        json.dump(data, json_file)


def log(message, level=xbmc.LOGDEBUG):
    """Write a message prefixed with the add-on id to the Kodi log."""
    xbmc.log('[{}] {}'.format(ADDON_ID, message), level)


def log_error(message):
    """Write an error message to the Kodi log."""
    log(message, xbmc.LOGERROR)


def notify(message):
    """Show a notification toast."""
    xbmcgui.Dialog().notification(ADDON_NAME, message, ADDON_ICON)
