# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for the main menu and the listings of titles."""

import time
import types
from unittest import mock

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase
from tests.support import title_model
from tests.support import titles_page

from resources.lib import account
from resources.lib import addon
from resources.lib import api


class RootTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        clock = types.SimpleNamespace(monotonic=lambda: support.CLOCK[0], time=time.time)
        patcher = mock.patch.object(account, 'time', clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_without_account_signing_in_leads_to_the_menu(self):
        items = self.dispatch()
        self.assertEqual(len(self.amazon.sent(account.AUTH_URL + 'register')), 1)
        self.assertIsNotNone(account.load())
        self.assertEqual(support.NOTIFICATIONS, ['L30120'])
        self.assertEqual(len(items), 3)
        self.assertTrue(support.PLUGIN_STATE['succeeded'])

    def test_without_account_a_cancelled_sign_in_lists_nothing(self):
        support.PROGRESS_CANCELED[0] = True
        self.assertEqual(self.dispatch(), [])
        self.assertIsNone(account.load())
        self.assertFalse(support.PLUGIN_STATE['succeeded'])
        self.assertEqual(support.BUILTINS, [])

    def test_the_menu_offers_movies_shows_and_search(self):
        support.sign_in()
        items = self.dispatch()
        self.assertEqual([url for url, list_item, is_folder in items],
                         [support.BASE_URL + 'movies/', support.BASE_URL + 'shows/',
                          support.BASE_URL + 'search/'])

    def test_synced_the_menu_offers_continue_watching_first(self):
        support.sign_in()
        support.SETTINGS[addon.SETTING_SYNC] = True
        items = self.dispatch()
        self.assertEqual(items[0][0], support.BASE_URL + 'continue/')
        self.assertEqual(len(items), 4)

    def test_an_unknown_route_lists_nothing(self):
        self.dispatch('nowhere')
        self.assertFalse(support.PLUGIN_STATE['succeeded'])
        self.assertEqual(len(self.errors()), 1)


class TitlesTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()

    def test_movies_in_prime_are_listed_with_their_details(self):
        self.amazon.pages[api.SEARCH] = titles_page(title_model(
            'm1', 'Dune', runtimeMillis=9300000, publicReleaseDate=1634256000000,
            regulatoryRating='12'))
        items = self.dispatch('search/results', '?q=dune')
        url, list_item, is_folder = items[0]
        self.assertEqual(url, support.BASE_URL + 'play/?id=m1')
        self.assertFalse(is_folder)
        self.assertEqual(list_item.properties['IsPlayable'], 'true')
        self.assertEqual(list_item.art['poster'], 'https://images.example/m1.jpg')
        self.assertEqual(list_item.art['fanart'], 'https://images.example/m1-hero.jpg')
        self.assertEqual(list_item.info_tag.values['Title'], 'Dune')
        self.assertEqual(list_item.info_tag.values['Plot'], 'About Dune')
        self.assertEqual(list_item.info_tag.values['Duration'], 9300)
        self.assertEqual(list_item.info_tag.values['Premiered'], '2021-10-15')
        self.assertEqual(list_item.info_tag.values['Mpaa'], '12')

    def test_amazons_maturity_rating_stands_in_for_a_missing_rating(self):
        self.amazon.pages[api.SEARCH] = titles_page(title_model(
            'm1', 'Dune', amazonMaturityRating='16+'))
        url, list_item, is_folder = self.dispatch('search/results', '?q=dune')[0]
        self.assertEqual(list_item.info_tag.values['Mpaa'], '16+')

    def test_titles_outside_prime_are_left_out(self):
        self.amazon.pages[api.SEARCH] = titles_page(
            title_model('m1', 'Dune'),
            title_model('m2', 'Bought', in_prime=False),
            title_model('s1', 'Bought show', 'SERIES', in_prime=False))
        self.assertEqual(self.labels(self.dispatch('search/results', '?q=dune')), ['Dune'])

    def test_entries_that_link_nowhere_are_left_out(self):
        page = titles_page(title_model('m1', 'Dune'))
        page['titles'][0]['collectionItemList'].append({'model': {'title': 'Advert'}})
        self.amazon.pages[api.SEARCH] = page
        self.assertEqual(self.labels(self.dispatch('search/results', '?q=dune')), ['Dune'])

    def test_pages_are_asked_for_in_kodis_language(self):
        support.LANGUAGE[0] = 'en'
        support.INFO_LABELS['System.Locale(iso)'] = 'GB'
        self.amazon.pages[api.SEARCH] = titles_page()
        self.dispatch('search/results', '?q=dune')
        request = self.amazon.pages_sent(api.SEARCH)[0]
        self.assertEqual(request.query['uxLocale'], 'en_GB')
        self.assertEqual(request.headers['Authorization'], 'Bearer access-1')

    def test_an_error_of_amazon_is_reported(self):
        self.dispatch('search/results', '?q=dune')
        self.assertFalse(support.PLUGIN_STATE['succeeded'])
        self.assertEqual(support.NOTIFICATIONS, ['L30125'])
        self.assertEqual(len(self.errors()), 1)

    def test_a_refused_access_token_is_reported(self):
        support.sign_in(expires_in=0)
        self.amazon.renewal = {'error': 'invalid_grant'}
        self.dispatch('search/results', '?q=dune')
        self.assertFalse(support.PLUGIN_STATE['succeeded'])
        self.assertEqual(support.NOTIFICATIONS, ['L30125'])

