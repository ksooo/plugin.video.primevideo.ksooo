# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for searching and the recent searches."""

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase
from tests.support import title_model
from tests.support import titles_page

from resources.lib import addon
from resources.lib import api
from resources.lib import router
from resources.lib import search


class SearchTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()
        self.amazon.pages[api.SEARCH] = titles_page(title_model('m1', 'Dune'))

    def test_search_offers_a_new_search_and_the_recent_ones(self):
        items = self.dispatch('search')
        self.assertEqual([(url, is_folder) for url, list_item, is_folder in items],
                         [(support.BASE_URL + 'search/new/', False),
                          (support.BASE_URL + 'search/recent/', True)])

    def test_a_new_search_shows_its_results_under_a_url_of_their_own(self):
        support.INPUT_ANSWER[0] = 'dune part'
        self.dispatch('search/new')
        self.assertEqual(support.BUILTINS, [
            'Container.Update(plugin://plugin.video.primevideo.ksooo/search/results/?q=dune+part)'])
        self.assertEqual(self.amazon.requests, [])

    def test_a_cancelled_new_search_goes_nowhere(self):
        self.dispatch('search/new')
        self.assertEqual(support.BUILTINS, [])

    def test_the_results_of_a_search_are_listed(self):
        items = self.dispatch('search/results', '?q=dune')
        self.assertEqual(self.amazon.pages_sent(api.SEARCH)[0].query['phrase'], 'dune')
        self.assertEqual(self.labels(items), ['Dune'])
        self.assertEqual(support.PLUGIN_STATE['category'], 'dune')

    def test_synced_movies_cannot_be_marked_or_reset_in_kodi(self):
        support.SETTINGS[addon.SETTING_SYNC] = True
        url, list_item, is_folder = self.dispatch('search/results', '?q=dune')[0]
        self.assertEqual({name: list_item.properties.get(name) for name in router.UNSYNCABLE_CHANGES},
                         dict.fromkeys(router.UNSYNCABLE_CHANGES, 'false'))


class RecentSearchesTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()
        self.amazon.pages[api.SEARCH] = titles_page()

    def test_searches_are_listed_the_newest_first(self):
        for query in ('dune', 'reacher', 'dune'):
            self.dispatch('search/results', '?q=' + query)
        items = self.dispatch('search/recent')
        self.assertEqual(self.labels(items), ['dune', 'reacher'])
        self.assertEqual(items[0][0], support.BASE_URL + 'search/results/?q=dune')
        self.assertTrue(items[0][2])
        self.assertFalse(support.PLUGIN_STATE['cacheToDisc'])

    def test_only_the_latest_searches_are_kept(self):
        for number in range(search.HISTORY_SIZE + 1):
            search.remember('query {}'.format(number))
        recent = search.recent()
        self.assertEqual(len(recent), search.HISTORY_SIZE)
        self.assertEqual(recent[0], 'query {}'.format(search.HISTORY_SIZE))
        self.assertNotIn('query 0', recent)

    def test_a_search_can_be_deleted_from_its_context_menu(self):
        search.remember('dune')
        url, list_item, is_folder = self.dispatch('search/recent')[0]
        self.assertEqual(list_item.context_menu, [(
            'L30205', 'RunPlugin(plugin://plugin.video.primevideo.ksooo/search/forget/?q=dune)')])

    def test_deleting_a_search_asks_first(self):
        search.remember('reacher')
        search.remember('dune')
        self.dispatch('search/forget', '?q=dune')
        self.assertEqual(support.CONFIRMATIONS, ['L30206'])
        self.assertEqual(search.recent(), ['reacher'])
        self.assertEqual(support.BUILTINS, ['Container.Refresh'])

    def test_a_search_stays_unless_deleting_is_confirmed(self):
        search.remember('dune')
        support.CONFIRM_ANSWER[0] = False
        self.dispatch('search/forget', '?q=dune')
        self.assertEqual(search.recent(), ['dune'])
        self.assertEqual(support.BUILTINS, [])
