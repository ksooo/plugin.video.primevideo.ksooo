# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for the folder of titles to continue watching."""

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase
from tests.support import title_model
from tests.test_shows import details_page
from tests.test_shows import episode
from tests.test_shows import season

from resources.lib import account
from resources.lib import addon
from resources.lib import api


def card(title_id, name, content_type, play_id, resume_ms, runtime_ms=3000000):
    """A title of the continue watching row."""
    return {'model': title_model(title_id, name, content_type, runtimeMillis=runtime_ms,
                                 cardDecoration={'playbackLinkAction': {
                                     'type': 'player', 'titleId': play_id,
                                     'resumeTimecodeMillis': resume_ms}})}


def row(tags, *cards):
    return {'headerText': 'Fortsetzen', 'tags': tags, 'collectionItemList': list(cards)}


def landing_page(collections, start_index=None):
    page = {'collections': collections, 'paginationModel': None}
    if start_index is not None:
        page['paginationModel'] = {'id': 'swift-{}'.format(start_index), 'startIndex': start_index,
                                   'pageContext': {'parameters': {'pageId': 'home',
                                                                  'serviceToken': None}}}
    return page


OTHER_ROW = row(['isOriginals'], card('o1', 'Original', 'MOVIE', 'o1', 0))


class ContinueWatchingTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()
        support.SETTINGS[addon.SETTING_SYNC] = True
        self.continue_row = row(
            ['watchNextCarousel', 'watchlist'],
            card('se6', 'The Expanse - Season 6', 'SEASON', 'e2', 0, runtime_ms=2754000),
            card('m1', 'Winterkrieg', 'MOVIE', 'm1', 300000, runtime_ms=7618000))
        self.amazon.pages[api.LANDING] = landing_page([OTHER_ROW], start_index=4)
        self.amazon.pages[api.LANDING_NEXT] = lambda query: landing_page(
            [OTHER_ROW, self.continue_row], start_index=24)
        self.details = {
            'e2': details_page(season('se6', 6), [season('se6', 6)], [
                episode('e1', 1, seasonNumber=6),
                episode('e2', 2, seasonNumber=6, title='Azure Dragon', runtimeSeconds=2627,
                        timecodeSeconds=1200, completedAfterSeconds=2416)]),
            'm1': {'title': 'Winterkrieg', 'synopsis': 'About Winterkrieg',
                   'detailPageHeroImageUrl': 'https://images.example/m1-details-hero.jpg'}}
        self.amazon.pages[api.DETAILS] = lambda query: self.details[query['itemId']]

    def test_the_menu_offers_it_first(self):
        items = self.dispatch()
        self.assertEqual(items[0][0], support.BASE_URL + 'continue/')
        self.assertEqual(self.labels(items)[0], 'L30210')

    def test_the_titles_play_the_movie_or_episode_due(self):
        items = self.dispatch('continue')
        self.assertEqual([(url, list_item.label, is_folder) for url, list_item, is_folder in items],
                         [(support.BASE_URL + 'play/?id=e2', 'Azure Dragon', False),
                          (support.BASE_URL + 'play/?id=m1', 'Winterkrieg', False)])
        self.assertEqual([list_item.info_tag.values['MediaType'] for url, list_item, f in items],
                         ['episode', 'movie'])
        self.assertEqual(support.PLUGIN_STATE['category'], 'L30210')
        self.assertFalse(support.PLUGIN_STATE['cacheToDisc'])

    def test_episodes_are_labelled_with_their_show_and_number(self):
        self.dispatch('continue')
        self.assertEqual(support.PLUGIN_STATE['label_masks'], ['[%Z – ][%H ]%T'])

    def test_an_episode_has_the_details_of_its_season(self):
        url, list_item, is_folder = self.dispatch('continue')[0]
        tag = list_item.info_tag.values
        self.assertEqual((tag['TvShowTitle'], tag['Season'], tag['Episode'], tag['Title']),
                         ('The Expanse', 6, 2, 'Azure Dragon'))
        self.assertEqual(tag['Plot'], 'About episode 2')
        self.assertEqual(tag['ResumePoint'], (1200, 2627))
        self.assertEqual(list_item.art['poster'], 'https://images.example/se6.jpg')

    def test_a_movie_has_its_plot_and_fanart_and_amazons_position(self):
        url, list_item, is_folder = self.dispatch('continue')[1]
        tag = list_item.info_tag.values
        self.assertEqual(tag['Plot'], 'About Winterkrieg')
        self.assertEqual(tag['ResumePoint'], (300, 7618))
        self.assertEqual(list_item.art['fanart'], 'https://images.example/m1-details-hero.jpg')
        self.assertEqual(list_item.art['poster'], 'https://images.example/m1.jpg')

    def test_unsynced_the_titles_have_no_position_from_amazon(self):
        support.SETTINGS[addon.SETTING_SYNC] = False
        items = self.dispatch('continue')
        self.assertEqual(self.labels(items), ['Azure Dragon', 'Winterkrieg'])
        self.assertEqual([list_item.info_tag.values.get('ResumePoint')
                          for url, list_item, is_folder in items], [None, None])

    def test_an_episode_missing_from_its_details_keeps_the_title_of_the_row(self):
        self.details['e2']['episodes'].pop()
        url, list_item, is_folder = self.dispatch('continue')[0]
        self.assertEqual((url, list_item.label), (support.BASE_URL + 'play/?id=e2',
                                                  'The Expanse - Season 6'))
        self.assertEqual(list_item.info_tag.values['MediaType'], 'episode')

    def test_the_details_are_asked_for_what_is_played_with_one_token_renewal(self):
        support.sign_in(expires_in=0)
        self.dispatch('continue')
        self.assertEqual(sorted(request.query['itemId']
                                for request in self.amazon.pages_sent(api.DETAILS)), ['e2', 'm1'])
        self.assertEqual(len(self.amazon.sent(account.AUTH_URL + 'token')), 1)

    def test_failed_details_are_reported(self):
        del self.details['m1']
        self.amazon.pages[api.DETAILS] = lambda query: self.details.get(query['itemId'])
        self.assertEqual(self.dispatch('continue'), [])
        self.assertFalse(support.PLUGIN_STATE['succeeded'])
        self.assertEqual(support.NOTIFICATIONS, ['L30125'])

    def test_the_row_is_looked_for_on_the_home_page(self):
        self.dispatch('continue')
        initial = self.amazon.pages_sent(api.LANDING, api.LANDING_PATH)
        self.assertEqual([(request.query['pageType'], request.query['pageId'])
                          for request in initial], [('home', 'home')])
        query = self.amazon.pages_sent(api.LANDING_NEXT, api.LANDING_PATH)[0].query
        self.assertEqual((query['startIndex'], query['swiftId'], query['pageSize'], query['pageId']),
                         ('4', 'swift-4', str(api.LANDING_PAGE_SIZE), 'home'))
        self.assertNotIn('serviceToken', query)

    def test_an_empty_row_needs_no_details(self):
        self.continue_row['collectionItemList'] = []
        self.assertEqual(self.dispatch('continue'), [])
        self.assertEqual(self.amazon.pages_sent(api.DETAILS), [])

    def test_a_row_on_the_first_page_needs_no_further_page(self):
        self.amazon.pages[api.LANDING] = landing_page([self.continue_row], start_index=4)
        self.assertEqual(len(self.dispatch('continue')), 2)
        self.assertEqual(self.amazon.pages_sent(api.LANDING_NEXT, api.LANDING_PATH), [])

    def test_without_the_row_the_folder_is_empty_after_a_few_pages(self):
        self.amazon.pages[api.LANDING_NEXT] = lambda query: landing_page(
            [OTHER_ROW], start_index=int(query['startIndex']) + 20)
        self.assertEqual(self.dispatch('continue'), [])
        self.assertTrue(support.PLUGIN_STATE['succeeded'])
        self.assertEqual(len(self.amazon.pages_sent(api.LANDING_NEXT, api.LANDING_PATH)),
                         api.MAX_LANDING_NEXT_PAGES)

    def test_the_last_page_ends_the_search(self):
        self.amazon.pages[api.LANDING_NEXT] = lambda query: landing_page([OTHER_ROW])
        self.assertEqual(self.dispatch('continue'), [])
        self.assertEqual(len(self.amazon.pages_sent(api.LANDING_NEXT, api.LANDING_PATH)), 1)

    def test_a_failed_home_page_is_reported(self):
        del self.amazon.pages[api.LANDING]
        self.dispatch('continue')
        self.assertFalse(support.PLUGIN_STATE['succeeded'])
        self.assertEqual(support.NOTIFICATIONS, ['L30125'])
