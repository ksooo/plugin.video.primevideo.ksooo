# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Skipping the parts of a title Amazon marks, such as intros and recaps, while it plays."""

import xbmc
import xbmcgui

from . import addon

#: Values of the setting SETTING_SKIP.
WITH_BUTTON = 0
AUTOMATICALLY = 1
NEVER = 2

#: A part this close to its end is no longer skipped.
END_MARGIN_SECONDS = 2

#: The button only shows over video played full screen, without any dialogue open
#: but the information Kodi shows at the start, which lets every key through.
FULLSCREEN_VIDEO_WINDOW = 12005
NO_DIALOG = 9999
FULLSCREEN_INFO_DIALOG = 10142

LABELS = {'RECAP': 30300, 'INTRO': 30301}
OTHER_LABEL = 30302

#: While the button shows, its window gets the keys, translated by Kodi's global
#: keymap. Navigation keys are passed on as what Kodi's default keymap makes of
#: them in full screen video; player keys such as Pause reach Kodi anyway.
FORWARDED_ACTIONS = {
    xbmcgui.ACTION_MOVE_LEFT: 'StepBack',
    xbmcgui.ACTION_MOVE_RIGHT: 'StepForward',
    xbmcgui.ACTION_MOVE_UP: 'ChapterOrBigStepForward',
    xbmcgui.ACTION_MOVE_DOWN: 'ChapterOrBigStepBack',
    xbmcgui.ACTION_CONTEXT_MENU: 'OSD',
}

#: Actions that leave the button where it is: pressing it, and the mouse moving over it.
KEPT_ACTIONS = (0, xbmcgui.ACTION_SELECT_ITEM, xbmcgui.ACTION_MOUSE_MOVE)

#: Where the button shows, in the 1280x720 coordinates of an add-on's window.
BUTTON_X, BUTTON_Y, BUTTON_WIDTH, BUTTON_HEIGHT = 920, 600, 300, 56
#: Kodi's XBFONT_CENTER_X | XBFONT_CENTER_Y.
CENTERED = 0x02 | 0x04

#: How long the button stays hidden before its window closes, for Kodi to
#: redraw where it was.
HIDE_MILLISECONDS = 100


class Skipper:
    """Skips or offers to skip the parts of a title, as the setting says."""

    def __init__(self, skips, player):
        mode = addon.get_int_setting(addon.SETTING_SKIP)
        self._automatically = mode == AUTOMATICALLY
        self._skips = [] if mode == NEVER else list(skips)
        self._player = player
        #: Parts skipped, or whose button was dismissed: they are not offered again.
        self._done = set()
        self._button = None

    def update(self, position):
        """Act on the playback having reached position, in seconds."""
        index = next((index for index, part in enumerate(self._skips)
                      if index not in self._done
                      and part.start_seconds <= position < part.end_seconds - END_MARGIN_SECONDS),
                     None)
        if self._button is not None and self._button.index != index:
            self.close()
        if index is None:
            return
        if self._automatically:
            self._skip(index)
        elif self._button is None and _video_in_front():
            self._button = _Button(index, addon.localize(LABELS.get(self._skips[index].kind,
                                                                    OTHER_LABEL)),
                                   self._skip, self._dismiss)
            self._button.show()

    def close(self):
        if self._button is not None:
            self._button.close()
            self._button = None

    def _skip(self, index):
        self._done.add(index)
        self.close()
        part = self._skips[index]
        addon.log('skipping {} to {} s'.format(part.kind, part.end_seconds))
        self._player.seekTime(part.end_seconds)

    def _dismiss(self, index):
        self._done.add(index)
        self.close()


def _video_in_front():
    return (xbmcgui.getCurrentWindowId() == FULLSCREEN_VIDEO_WINDOW
            and xbmcgui.getCurrentWindowDialogId() in (NO_DIALOG, FULLSCREEN_INFO_DIALOG))


class _Button(xbmcgui.WindowDialog):
    """The button over the video. Kodi calls back while the add-on waits in waitForAbort."""

    def __init__(self, index, label, on_skip, on_dismiss):
        super().__init__()
        self.index = index
        self._on_skip = on_skip
        self._on_dismiss = on_dismiss
        self._control = xbmcgui.ControlButton(
            BUTTON_X, BUTTON_Y, BUTTON_WIDTH, BUTTON_HEIGHT, label,
            focusTexture=addon.media_path('skip-focus.png'),
            noFocusTexture=addon.media_path('skip-nofocus.png'),
            textColor='0xFFF0F0F0', focusedColor='0xFF101010', alignment=CENTERED)
        self.addControl(self._control)
        self.setFocus(self._control)

    def close(self):
        # Over video on a surface of its own, as on Android, Kodi redraws the
        # interface only where something changed, which closing a window does
        # not mark; hiding the button does.
        self._control.setVisible(False)
        xbmc.sleep(HIDE_MILLISECONDS)
        super().close()

    def onControl(self, control):
        if control.getId() == self._control.getId():
            self._on_skip(self.index)

    def onAction(self, action):
        action_id = action.getId()
        if action_id in KEPT_ACTIONS:
            return
        self._on_dismiss(self.index)
        forwarded = FORWARDED_ACTIONS.get(action_id)
        if forwarded:
            xbmc.executebuiltin('Action({})'.format(forwarded))
