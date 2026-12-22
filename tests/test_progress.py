# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for reporting playback in Kodi to the account."""

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase

from resources.lib import account
from resources.lib import api
from resources.lib import progress

URL = 'http://127.0.0.1:1234/manifest.mpd'


class FollowTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()
        self.client = api.Client(account.load())

    def follow(self, *playback):
        support.PLAYBACK[:] = playback
        progress.follow(self.client, 'm1', URL)

    def test_start_and_stop_are_reported_with_the_positions(self):
        self.follow((URL, 600.4), (URL, 601.4), (URL, 602.4), None)
        self.assertEqual(self.amazon.reports(), [('m1', 'START', '600'), ('m1', 'STOP', '602')])

    def test_the_position_is_reported_as_often_as_amazon_asks(self):
        self.amazon.progress = support.progress_response(interval_seconds=2)
        self.follow(*[(URL, second) for second in range(10, 16)])
        self.assertEqual(self.amazon.reports(), [
            ('m1', 'START', '10'), ('m1', 'PLAY', '12'), ('m1', 'PLAY', '14'), ('m1', 'STOP', '15')])
        self.assertEqual(self.amazon.sent(support.ATV_URL + api.PROGRESS_PATH)[0].query['deviceID'],
                         'serial-1')

    def test_without_an_interval_from_amazon_the_default_holds(self):
        self.amazon.progress = {'message': {'statusCode': 'SUCCESS', 'body': {}}}
        seconds = progress.REPORT_INTERVAL_SECONDS
        self.follow(*[(URL, second) for second in range(seconds + 1)])
        self.assertEqual([event for title, event, timecode in self.amazon.reports()],
                         ['START', 'PLAY', 'STOP'])

    def test_playback_starting_late_is_waited_for(self):
        self.follow(None, None, (URL, 0), None)
        self.assertEqual(self.amazon.reports(), [('m1', 'START', '0'), ('m1', 'STOP', '0')])

    def test_nothing_is_reported_if_playback_never_starts(self):
        self.follow(*[None] * (progress.START_TIMEOUT_SECONDS + 5))
        self.assertEqual(self.amazon.reports(), [])

    def test_another_file_played_is_not_reported(self):
        self.follow(('http://elsewhere/video.mp4', 10))
        self.assertEqual(self.amazon.reports(), [])

    def test_playing_another_file_ends_the_playback(self):
        self.follow((URL, 10), ('http://elsewhere/video.mp4', 0))
        self.assertEqual(self.amazon.reports(), [('m1', 'START', '10'), ('m1', 'STOP', '10')])

    def test_a_refused_report_is_logged_and_playback_followed_on(self):
        self.amazon.progress = {'message': {'statusCode': 'ERROR'}}
        self.follow((URL, 10), (URL, 11), None)
        self.assertEqual([event for title, event, timecode in self.amazon.reports()],
                         ['START', 'STOP'])
        self.assertEqual(len(self.errors()), 2)
