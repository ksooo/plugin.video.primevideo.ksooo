# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Reporting playback in Kodi to the account, so that Amazon's apps continue where Kodi stopped."""

import xbmc

from . import addon
from . import api
from . import http

#: How often the position is reported if Amazon does not ask for another interval.
REPORT_INTERVAL_SECONDS = 180

#: How long Kodi may take to start playing after the manifest was fetched.
START_TIMEOUT_SECONDS = 30


def follow(client, title_id, url, on_position=lambda position: None, report=True):
    """Follow the playback of url for as long as Kodi plays it.

    Every second, on_position gets the position played at. With report, the
    playback is reported as that of title_id.
    """
    monitor = xbmc.Monitor()
    player = xbmc.Player()
    waited = 0
    position = _position(player, url)
    while position is None:
        if waited >= START_TIMEOUT_SECONDS or monitor.waitForAbort(1):
            return
        waited += 1
        position = _position(player, url)

    interval = _report(client, title_id, 'START', position) if report else None
    on_position(position)
    seconds = 0
    while not monitor.waitForAbort(1):
        current = _position(player, url)
        if current is None:
            break
        position = current
        on_position(position)
        seconds += 1
        if report and seconds >= interval:
            interval = _report(client, title_id, 'PLAY', position)
            seconds = 0
    if report:
        _report(client, title_id, 'STOP', position)


def _report(client, title_id, event, position):
    """Report the event and return the seconds until the next report."""
    try:
        interval = client.report_progress(title_id, event, position)
    except (api.ApiError, http.RequestError) as error:
        addon.log_error('reporting playback failed: {}'.format(error))
        interval = None
    return interval or REPORT_INTERVAL_SECONDS


def _position(player, url):
    """Return the position Kodi plays url at, None if it plays something else or nothing."""
    if not player.isPlaying():
        return None
    try:
        if player.getPlayingFile() == url:
            return player.getTime()
    except RuntimeError:
        # Playback stopped since the check above.
        pass
    return None
