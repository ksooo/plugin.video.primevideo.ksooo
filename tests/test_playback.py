# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for playing a title through inputstream.adaptive."""

import base64
import json
from unittest import mock
from urllib.parse import parse_qsl
from urllib.parse import urlsplit

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase

from resources.lib import addon
from resources.lib import api
from resources.lib import router
from resources.lib import skip

MANIFEST_URL = 'http://127.0.0.1:1234/manifest.mpd'


class FakeManifestServer:
    """Records the manifest instead of serving it."""

    instances = []
    #: Whether ISA fetches the manifest.
    fetched = True

    def __init__(self, manifest):
        self.manifest = manifest
        self.url = MANIFEST_URL
        self.served = False
        FakeManifestServer.instances.append(self)

    def serve(self, timeout_seconds, aborted):
        self.served = FakeManifestServer.fetched
        return self.served


class PlaybackTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()
        FakeManifestServer.instances = []
        FakeManifestServer.fetched = True
        patcher = mock.patch.object(router, 'ManifestServer', FakeManifestServer)
        patcher.start()
        self.addCleanup(patcher.stop)

    def served_manifest(self):
        return FakeManifestServer.instances[0].manifest

    def play(self):
        self.dispatch('play', '?id=m1')
        return support.PLUGIN_STATE['resolved_item']

    def playback_request(self):
        return self.amazon.sent(support.ATV_URL + api.PLAYBACK_PATH)[0]

    def license(self, list_item):
        drm = json.loads(list_item.properties['inputstream.adaptive.drm'])
        return drm['com.widevine.alpha']['license']

    def test_the_default_manifest_is_played_by_inputstream_adaptive(self):
        list_item = self.play()
        self.assertTrue(support.PLUGIN_STATE['resolved'])
        self.assertEqual(list_item.path, MANIFEST_URL)
        self.assertTrue(FakeManifestServer.instances[0].served)
        self.assertIn('<BaseURL>https://cdn2.example/title/</BaseURL>', self.served_manifest())
        self.assertEqual(list_item.mime_type, 'application/dash+xml')
        self.assertFalse(list_item.content_lookup)
        self.assertEqual(list_item.properties['inputstream'], 'inputstream.adaptive')
        self.assertEqual(self.playback_request().query['asin'], 'm1')

    def test_any_manifest_is_played_without_a_default(self):
        del self.amazon.playback['playbackUrls']['defaultUrlSetId']
        self.amazon.manifests['https://cdn1.example/title/manifest.mpd'] = support.MANIFEST
        self.play()
        self.assertIn('<BaseURL>https://cdn1.example/title/</BaseURL>', self.served_manifest())

    def test_the_subtitles_are_added_to_the_manifest(self):
        self.play()
        manifest = self.served_manifest()
        self.assertIn('https://timedtext.example/de-de-subtitle.ttml2', manifest)
        self.assertIn('https://timedtext.example/en-us-sdh.ttml2', manifest)
        self.assertIn('https://timedtext.example/de-de-narrative.ttml2', manifest)
        query = self.playback_request().query
        self.assertEqual(query['desiredResources'],
                         'PlaybackUrls,SubtitleUrls,ForcedNarratives,TransitionTimecodes')
        self.assertEqual(query['subtitleFormat'], 'TTMLv2')

    def test_audio_description_is_not_played_by_default(self):
        self.amazon.manifests['https://cdn2.example/title/manifest.mpd'] = support.MANIFEST.replace(
            '</Period>', '<AdaptationSet audioTrackId="de-de_descriptive_0" contentType="audio">'
                         '</AdaptationSet></Period>')
        self.play()
        self.assertIn('audioTrackId="de-de_descriptive_0" contentType="audio" default="false" '
                      'impaired="true">', self.served_manifest())

    def test_a_manifest_that_cannot_be_loaded_is_reported(self):
        self.amazon.manifests.clear()
        self.dispatch('play', '?id=m1')
        self.assertFalse(support.PLUGIN_STATE['resolved'])
        self.assertEqual(support.NOTIFICATIONS, ['L30126'])
        self.assertEqual(FakeManifestServer.instances, [])

    def test_a_manifest_never_fetched_is_logged(self):
        FakeManifestServer.fetched = False
        support.PLAYBACK[:] = [(MANIFEST_URL, 0), None]
        self.play()
        self.assertEqual(len(self.errors()), 1)
        self.assertEqual(self.amazon.reports(), [])

    def test_the_playback_is_reported_to_the_account(self):
        support.SETTINGS[addon.SETTING_SYNC] = True
        support.PLAYBACK[:] = [(MANIFEST_URL, 300), (MANIFEST_URL, 301), None]
        self.play()
        self.assertEqual(self.amazon.reports(), [('m1', 'START', '300'), ('m1', 'STOP', '301')])

    def test_unsynced_the_playback_is_not_reported_but_skipped(self):
        support.INT_SETTINGS[addon.SETTING_SKIP] = skip.AUTOMATICALLY
        support.PLAYBACK[:] = [(MANIFEST_URL, 5), (MANIFEST_URL, 10), None]
        self.play()
        self.assertEqual(self.amazon.reports(), [])
        self.assertEqual(support.SEEKS, [65])

    def test_the_parts_amazon_marks_are_skipped(self):
        support.INT_SETTINGS[addon.SETTING_SKIP] = skip.AUTOMATICALLY
        support.PLAYBACK[:] = [(MANIFEST_URL, 5), (MANIFEST_URL, 10), (MANIFEST_URL, 620), None]
        self.play()
        self.assertEqual(support.SEEKS, [65, 708])

    def test_the_button_goes_with_the_playback(self):
        support.PLAYBACK[:] = [(MANIFEST_URL, 620), (MANIFEST_URL, 621), None]
        self.play()
        self.assertEqual(support.WINDOWS, [])

    def test_a_title_without_marked_parts_plays(self):
        del self.amazon.playback['transitionTimecodes']
        support.INT_SETTINGS[addon.SETTING_SKIP] = skip.AUTOMATICALLY
        support.PLAYBACK[:] = [(MANIFEST_URL, 620), None]
        self.play()
        self.assertEqual(support.SEEKS, [])

    def test_the_license_is_asked_for_with_the_access_token(self):
        license = self.license(self.play())
        query = dict(parse_qsl(urlsplit(license['server_url']).query))
        self.assertEqual(query['asin'], 'm1')
        self.assertEqual(query['desiredResources'], 'Widevine2License')
        self.assertNotIn('subtitleFormat', query)
        headers = dict(parse_qsl(license['req_headers']))
        self.assertEqual(headers['Authorization'], 'Bearer access-1')
        self.assertEqual(base64.b64decode(license['req_data']), b'widevine2Challenge={CHA-B64U}')
        self.assertEqual(license['unwrapper_params'], {'path_data': 'widevine2License/license'})

    def test_widevine_l1_gets_uhd_with_the_hdr_formats_of_the_display(self):
        support.WIDEVINE_LEVEL[0] = 'L1'
        support.INFO_LABELS['System.SupportedHDRTypes'] = 'HDR10, Dolby Vision, HLG'
        license = self.license(self.play())
        for query in (self.playback_request().query,
                      dict(parse_qsl(urlsplit(license['server_url']).query))):
            self.assertEqual(query['deviceVideoQualityOverride'], 'UHD')
            self.assertEqual(query['deviceHdrFormatsOverride'], 'DolbyVision,Hdr10')

    def test_widevine_l1_without_hdr_display_gets_no_hdr(self):
        support.WIDEVINE_LEVEL[0] = 'L1'
        self.play()
        self.assertEqual(self.playback_request().query['deviceHdrFormatsOverride'], 'None')

    def test_other_widevine_levels_get_sd(self):
        for level in ('L3', ''):
            with self.subTest(level=level):
                support.reset()
                support.sign_in()
                support.addon.widevine_security_level.cache_clear()
                support.WIDEVINE_LEVEL[0] = level
                del self.amazon.requests[:]
                self.play()
                query = self.playback_request().query
                self.assertEqual(query['deviceVideoQualityOverride'], 'SD')
                self.assertNotIn('deviceHdrFormatsOverride', query)

    def test_a_title_amazon_refuses_is_reported(self):
        self.amazon.playback = {'errorsByResource': {'PlaybackUrls': {
            'errorCode': 'PRS.NoRights.NotOwned'}}}
        self.dispatch('play', '?id=m1')
        self.assertFalse(support.PLUGIN_STATE['resolved'])
        self.assertEqual(support.NOTIFICATIONS, ['L30126'])
        self.assertEqual(len(self.errors()), 1)
