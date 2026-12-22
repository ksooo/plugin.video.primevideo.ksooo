# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for resources.lib.manifest."""

from xml.etree import ElementTree

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase

from resources.lib import api
from resources.lib import manifest

MANIFEST_URL = 'https://cdn.example/a/b/title_corrected.mpd'
NS = {'dash': 'urn:mpeg:dash:schema:mpd:2011'}
MPD = ('<MPD xmlns="urn:mpeg:dash:schema:mpd:2011" type="static">'
       '<Period duration="PT2H"><AdaptationSet contentType="video"><Representation id="1">'
       '<BaseURL>video_1.mp4</BaseURL></Representation></AdaptationSet></Period></MPD>')


def subtitle(language='de-de', name='Deutsch', forced=False, impaired=False):
    return api.Subtitle(language=language, name=name,
                        url='https://timedtext.example/{}.ttml2?a=1&b=2'.format(language),
                        forced=forced, impaired=impaired)


class WithSubtitlesTest(AddonTestCase):

    def parse(self, subtitles, mpd=MPD):
        return ElementTree.fromstring(manifest.with_subtitles(mpd, MANIFEST_URL, subtitles))

    def text_sets(self, root):
        return root.findall('dash:Period/dash:AdaptationSet[@contentType="text"]', NS)

    def test_segments_are_loaded_from_where_the_manifest_came_from(self):
        root = self.parse([])
        self.assertEqual(root.find('dash:BaseURL', NS).text, 'https://cdn.example/a/b/')
        self.assertEqual(list(root)[0].tag, '{urn:mpeg:dash:schema:mpd:2011}BaseURL')

    def test_each_subtitle_is_a_whole_ttml_file(self):
        text_sets = self.text_sets(self.parse([subtitle(), subtitle('es-419', 'Español')]))
        self.assertEqual([(text_set.get('lang'), text_set.get('name'), text_set.get('mimeType'))
                          for text_set in text_sets],
                         [('de-de', 'Deutsch', 'application/ttml+xml'),
                          ('es-419', 'Español', 'application/ttml+xml')])
        self.assertEqual(text_sets[0].find('dash:Representation/dash:BaseURL', NS).text,
                         'https://timedtext.example/de-de.ttml2?a=1&b=2')
        self.assertEqual(len({text_set.find('dash:Representation', NS).get('id')
                              for text_set in text_sets}), 2)

    def test_forced_and_hearing_impaired_subtitles_carry_their_role(self):
        text_sets = self.text_sets(self.parse([
            subtitle(), subtitle(forced=True), subtitle('en-us', 'English [CC]', impaired=True)]))
        self.assertEqual([[role.get('value') for role in text_set.findall('dash:Role', NS)]
                          for text_set in text_sets],
                         [[], ['forced-subtitle'], ['caption']])

    def test_names_are_escaped(self):
        text_sets = self.text_sets(self.parse([subtitle(name='Tom & "Jerry"')]))
        self.assertEqual(text_sets[0].get('name'), 'Tom & "Jerry"')

    def test_a_manifest_of_several_periods_gets_no_subtitles(self):
        mpd = MPD.replace('</Period>', '</Period><Period duration="PT1M"></Period>')
        root = self.parse([subtitle()], mpd)
        self.assertEqual(self.text_sets(root), [])
        self.assertEqual(root.find('dash:BaseURL', NS).text, 'https://cdn.example/a/b/')
        self.assertEqual(len(self.errors()), 1)
        self.assertEqual(support.NOTIFICATIONS, [])


def audio_set(track_id):
    """An audio AdaptationSet as Amazon's manifests hold it, marked as main like all others."""
    return ('<AdaptationSet audioTrackId="{0}" contentType="audio" group="1" lang="de" '
            'mimeType="audio/mp4"><Role schemeIdUri="urn:mpeg:dash:role:2011" value="main"/>'
            '<Representation id="{0}"><BaseURL>{0}.mp4</BaseURL></Representation>'
            '</AdaptationSet>').format(track_id)


class WithAudioFlagsTest(AddonTestCase):

    def flags(self, *track_ids):
        mpd = MPD.replace('</Period>', ''.join(audio_set(track_id) for track_id in track_ids)
                          + '</Period>')
        root = ElementTree.fromstring(manifest.with_audio_flags(mpd))
        return [(audio.get('audioTrackId'), audio.get('default'), audio.get('impaired'))
                for audio in root.findall('dash:Period/dash:AdaptationSet[@contentType="audio"]',
                                          NS)]

    def test_only_the_plain_audio_stays_default_and_audio_description_is_flagged(self):
        self.assertEqual(self.flags('de-de_descriptive_0', 'de-de_dialog_0',
                                    'en-us_boosteddialogmedium_0', 'en-us_commentary_0'),
                         [('de-de_descriptive_0', 'false', 'true'),
                          ('de-de_dialog_0', None, None),
                          ('en-us_boosteddialogmedium_0', 'false', None),
                          ('en-us_commentary_0', 'false', None)])

    def test_other_adaptation_sets_are_left_alone(self):
        self.assertEqual(manifest.with_audio_flags(MPD), MPD)
