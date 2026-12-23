# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for shows with their seasons and episodes."""

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase
from tests.support import title_model
from tests.support import titles_page

from resources.lib import addon
from resources.lib import api
from resources.lib import router


def season(season_id, number, in_prime=True):
    """A season as the details page lists it."""
    return {'titleId': season_id, 'seasonNumber': number, 'badges': {'prime': in_prime},
            'titleImageUrl': 'https://images.example/{}.jpg'.format(season_id),
            'detailPageHeroImageUrl': 'https://images.example/{}-hero.jpg'.format(season_id)}


def episode(episode_id, number, playable=True, **extra):
    """An episode as the details page lists it."""
    data = {'titleId': episode_id, 'episodeNumber': number, 'seasonNumber': 1,
            'title': 'Episode {}'.format(number), 'synopsis': 'About episode {}'.format(number),
            'playbackActions': [{'type': 'playback'}] if playable else []}
    data.update(extra)
    return data


def details_page(selected, seasons, episodes):
    return {'show': {'titleId': 'show', 'title': 'The Expanse'}, 'selectedSeason': selected,
            'seasons': seasons, 'episodes': episodes}


class ShowEntriesTest(AddonTestCase):

    def test_shows_and_seasons_open_as_folders(self):
        support.sign_in()
        self.amazon.pages[api.SEARCH] = titles_page(
            title_model('s1', 'The Expanse', 'SERIES'),
            title_model('se1', 'Reacher - Season 1', 'SEASON'))
        items = self.dispatch('search/results', '?q=expanse')
        self.assertEqual([(url, is_folder) for url, list_item, is_folder in items],
                         [(support.BASE_URL + 'show/?id=s1', True),
                          (support.BASE_URL + 'season/?id=se1', True)])
        self.assertEqual([list_item.info_tag.values['MediaType'] for url, list_item, f in items],
                         ['tvshow', 'season'])


class ShowTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()
        self.seasons = [season('se1', 1), season('se2', 2, in_prime=False), season('se3', 3)]
        self.pages = {
            'se1': details_page(season('se1', 1), self.seasons, [episode('e1', 1)]),
            'se3': details_page(season('se3', 3), self.seasons, [episode('e31', 1)]),
        }
        self.pages['s1'] = self.pages['se3']
        self.amazon.pages[api.DETAILS] = lambda query: self.pages[query['itemId']]

    def test_a_show_lists_its_seasons_in_prime(self):
        items = self.dispatch('show', '?id=s1')
        self.assertEqual([(url, list_item.label) for url, list_item, is_folder in items],
                         [(support.BASE_URL + 'season/?id=se1', 'Season 1'),
                          (support.BASE_URL + 'season/?id=se3', 'Season 3')])
        self.assertEqual(items[0][1].info_tag.values['TvShowTitle'], 'The Expanse')
        self.assertEqual(support.PLUGIN_STATE['category'], 'The Expanse')
        self.assertEqual(support.PLUGIN_STATE['content'], 'seasons')

    def test_a_show_with_a_single_season_lists_its_episodes(self):
        self.seasons[:] = [season('se3', 3)]
        items = self.dispatch('show', '?id=s1')
        self.assertEqual(self.labels(items), ['Episode 1'])
        self.assertEqual(len(self.amazon.pages_sent(api.DETAILS)), 1)

    def test_a_single_season_other_than_the_selected_one_is_asked_for(self):
        self.seasons[:] = [season('se1', 1)]
        items = self.dispatch('show', '?id=s1')
        self.assertEqual([url for url, list_item, is_folder in items],
                         [support.BASE_URL + 'play/?id=e1'])
        self.assertEqual([request.query['itemId'] for request in self.amazon.pages_sent(api.DETAILS)],
                         ['s1', 'se1'])

    def test_missing_details_are_reported(self):
        self.pages['s1'] = {'episodes': []}
        self.dispatch('show', '?id=s1')
        self.assertFalse(support.PLUGIN_STATE['succeeded'])
        self.assertEqual(support.NOTIFICATIONS, ['L30125'])


class SeasonTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()
        self.episodes = []
        self.amazon.pages[api.DETAILS] = lambda query: details_page(
            season('se1', 1), [season('se1', 1)], self.episodes)

    def test_episodes_are_listed_with_their_details(self):
        self.episodes[:] = [episode(
            'e1', 1, runtimeSeconds=3000, releaseDate=1450137600000, regulatoryRating='16',
            titleImageUrl169='https://images.example/still._BR-UHD_SX480_.png')]
        url, list_item, is_folder = self.dispatch('season', '?id=se1')[0]
        self.assertEqual(url, support.BASE_URL + 'play/?id=e1')
        self.assertFalse(is_folder)
        self.assertEqual(list_item.properties['IsPlayable'], 'true')
        self.assertEqual(list_item.art, {
            'thumb': 'https://images.example/still._UX1280_.png',
            'poster': 'https://images.example/se1.jpg',
            'fanart': 'https://images.example/se1-hero.jpg'})
        tag = list_item.info_tag.values
        self.assertEqual((tag['TvShowTitle'], tag['Season'], tag['Episode']), ('The Expanse', 1, 1))
        self.assertEqual(tag['Plot'], 'About episode 1')
        self.assertEqual(tag['Duration'], 3000)
        self.assertEqual(tag['FirstAired'], '2015-12-15')
        self.assertEqual(tag['Mpaa'], '16')
        self.assertEqual(support.PLUGIN_STATE['content'], 'episodes')

    def test_episodes_are_labelled_with_their_number_in_either_order(self):
        self.episodes[:] = [episode('e1', 1)]
        self.dispatch('season', '?id=se1')
        self.assertEqual(support.PLUGIN_STATE['sort_methods'], ['unsorted', 'episode'])
        self.assertEqual(support.PLUGIN_STATE['label_masks'], ['[%H ]%T', '[%H ]%T'])

    def test_episodes_show_amazons_progress(self):
        support.SETTINGS[addon.SETTING_SYNC] = True
        self.episodes[:] = [
            episode('e1', 1, runtimeSeconds=2745, timecodeSeconds=0, completedAfterSeconds=2525),
            episode('e2', 2, runtimeSeconds=2627, timecodeSeconds=2502, completedAfterSeconds=2416),
            episode('e3', 3, runtimeSeconds=2600, timecodeSeconds=1200, completedAfterSeconds=2392),
            episode('e4', 4, runtimeSeconds=2828)]
        tags = [list_item.info_tag.values for url, list_item, f in self.dispatch('season', '?id=se1')]
        self.assertEqual([(tag.get('Playcount'), tag.get('ResumePoint')) for tag in tags],
                         [(None, None), (1, None), (None, (1200, 2600)), (None, None)])

    def test_unsynced_episodes_leave_progress_to_kodi(self):
        self.episodes[:] = [
            episode('e2', 2, runtimeSeconds=2627, timecodeSeconds=2502, completedAfterSeconds=2416),
            episode('e3', 3, runtimeSeconds=2600, timecodeSeconds=1200, completedAfterSeconds=2392)]
        tags = [list_item.info_tag.values for url, list_item, f in self.dispatch('season', '?id=se1')]
        self.assertEqual([(tag.get('Playcount'), tag.get('ResumePoint')) for tag in tags],
                         [(None, None), (None, None)])

    def test_synced_episodes_cannot_be_marked_or_reset_in_kodi(self):
        support.SETTINGS[addon.SETTING_SYNC] = True
        self.episodes[:] = [episode('e1', 1)]
        url, list_item, is_folder = self.dispatch('season', '?id=se1')[0]
        self.assertEqual({name: list_item.properties.get(name) for name in router.UNSYNCABLE_CHANGES},
                         dict.fromkeys(router.UNSYNCABLE_CHANGES, 'false'))

    def test_unsynced_episodes_can_be_marked_and_reset_in_kodi(self):
        self.episodes[:] = [episode('e1', 1)]
        url, list_item, is_folder = self.dispatch('season', '?id=se1')[0]
        self.assertFalse(set(router.UNSYNCABLE_CHANGES) & set(list_item.properties))

    def test_a_still_without_modifiers_is_resized(self):
        self.episodes[:] = [episode('e1', 1, titleImageUrl169='https://images.example/still.jpg')]
        url, list_item, is_folder = self.dispatch('season', '?id=se1')[0]
        self.assertEqual(list_item.art['thumb'], 'https://images.example/still._UX1280_.jpg')

    def test_trailers_and_episodes_outside_prime_are_left_out(self):
        self.episodes[:] = [episode('t', 0), episode('e1', 1), episode('e2', 2, playable=False)]
        self.assertEqual(self.labels(self.dispatch('season', '?id=se1')), ['Episode 1'])
