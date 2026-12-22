# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for skipping intros and recaps."""

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase

import xbmc
import xbmcgui

from resources.lib import addon
from resources.lib import api
from resources.lib import skip

RECAP = api.Skip(kind='RECAP', start_seconds=8, end_seconds=65)
INTRO = api.Skip(kind='INTRO', start_seconds=618, end_seconds=708)


class SkipperTest(AddonTestCase):

    def skipper(self, *skips, mode=skip.WITH_BUTTON):
        support.INT_SETTINGS[addon.SETTING_SKIP] = mode
        skipper = skip.Skipper(skips or (RECAP, INTRO), xbmc.Player())
        self.addCleanup(skipper.close)
        return skipper

    @staticmethod
    def button():
        return support.WINDOWS[0] if support.WINDOWS else None

    def test_a_button_offers_to_skip_the_intro_while_it_plays(self):
        skipper = self.skipper()
        skipper.update(617)
        self.assertIsNone(self.button())
        skipper.update(618)
        self.assertEqual(self.button().focused.label, 'L30301')
        self.assertEqual(self.button().focused.textures,
                         (addon.media_path('skip-focus.png'), addon.media_path('skip-nofocus.png')))

    def test_the_recap_has_a_button_of_its_own(self):
        skipper = self.skipper()
        skipper.update(10)
        self.assertEqual(self.button().focused.label, 'L30300')

    def test_other_parts_get_a_plain_button(self):
        skipper = self.skipper(api.Skip(kind='INTRO_RECAP', start_seconds=0, end_seconds=60))
        skipper.update(1)
        self.assertEqual(self.button().focused.label, 'L30302')

    def test_pressing_the_button_skips_to_the_end_of_the_part(self):
        skipper = self.skipper()
        skipper.update(620)
        self.button().press()
        self.assertEqual(support.SEEKS, [708])
        self.assertIsNone(self.button())
        skipper.update(621)
        self.assertIsNone(self.button())

    def test_the_button_goes_once_the_part_is_over(self):
        skipper = self.skipper()
        skipper.update(620)
        skipper.update(706)
        self.assertIsNone(self.button())
        self.assertEqual(support.SEEKS, [])

    def test_a_part_about_to_end_is_not_offered(self):
        skipper = self.skipper()
        skipper.update(707)
        self.assertIsNone(self.button())

    def test_back_dismisses_the_button_for_the_part(self):
        skipper = self.skipper()
        skipper.update(620)
        self.button().act(xbmcgui.ACTION_NAV_BACK)
        self.assertIsNone(self.button())
        skipper.update(621)
        self.assertIsNone(self.button())
        self.assertEqual(support.BUILTINS, [])

    def test_navigation_keys_dismiss_the_button_and_reach_the_player(self):
        for action_id, forwarded in ((xbmcgui.ACTION_MOVE_LEFT, 'StepBack'),
                                     (xbmcgui.ACTION_MOVE_RIGHT, 'StepForward'),
                                     (xbmcgui.ACTION_MOVE_UP, 'ChapterOrBigStepForward'),
                                     (xbmcgui.ACTION_MOVE_DOWN, 'ChapterOrBigStepBack'),
                                     (xbmcgui.ACTION_CONTEXT_MENU, 'OSD')):
            with self.subTest(forwarded=forwarded):
                support.reset_output()
                skipper = self.skipper()
                skipper.update(620)
                self.button().act(action_id)
                self.assertIsNone(self.button())
                self.assertEqual(support.BUILTINS, ['Action({})'.format(forwarded)])

    def test_player_keys_dismiss_the_button_and_are_left_to_kodi(self):
        skipper = self.skipper()
        skipper.update(620)
        self.button().act(xbmcgui.ACTION_PAUSE)
        self.assertIsNone(self.button())
        self.assertEqual(support.BUILTINS, [])

    def test_the_mouse_moving_keeps_the_button(self):
        skipper = self.skipper()
        skipper.update(620)
        self.button().act(xbmcgui.ACTION_MOUSE_MOVE)
        self.assertIsNotNone(self.button())

    def test_the_next_part_is_offered_after_one_dismissed(self):
        skipper = self.skipper()
        skipper.update(10)
        self.button().act(xbmcgui.ACTION_NAV_BACK)
        skipper.update(620)
        self.assertEqual(self.button().focused.label, 'L30301')

    def test_no_button_over_kodi_s_menus_or_dialogues(self):
        skipper = self.skipper()
        support.WINDOW_IDS['window'] = 10025
        skipper.update(620)
        self.assertIsNone(self.button())
        support.WINDOW_IDS.update(window=skip.FULLSCREEN_VIDEO_WINDOW, dialog=12901)
        skipper.update(621)
        self.assertIsNone(self.button())
        support.WINDOW_IDS['dialog'] = skip.NO_DIALOG
        skipper.update(622)
        self.assertIsNotNone(self.button())

    def test_the_information_at_the_start_does_not_hold_the_button_back(self):
        skipper = self.skipper()
        support.WINDOW_IDS['dialog'] = skip.FULLSCREEN_INFO_DIALOG
        skipper.update(620)
        self.assertIsNotNone(self.button())

    def test_automatically_the_part_is_skipped_without_a_button(self):
        skipper = self.skipper(mode=skip.AUTOMATICALLY)
        skipper.update(618)
        skipper.update(619)
        self.assertEqual(support.SEEKS, [708])
        self.assertIsNone(self.button())

    def test_never_nothing_is_skipped(self):
        skipper = self.skipper(mode=skip.NEVER)
        skipper.update(620)
        self.assertIsNone(self.button())
        self.assertEqual(support.SEEKS, [])

    def test_closing_removes_the_button(self):
        skipper = self.skipper()
        skipper.update(620)
        skipper.close()
        self.assertIsNone(self.button())

    def test_the_button_is_hidden_before_its_window_closes(self):
        skipper = self.skipper()
        skipper.update(620)
        button = self.button()
        skipper.update(710)
        self.assertIsNone(self.button())
        self.assertFalse(button.closed_visible)
