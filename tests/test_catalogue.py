# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for browsing all movies and shows in Prime and their genres."""

import base64
import time
import types
from unittest import mock

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase
from tests.support import title_model

from resources.lib import addon
from resources.lib import api

PRIME = 'p_n_ways_to_watch=7448695031'
ALL_VIDEOS = 'p_n_ways_to_watch=7448694031'
MOVIES = 'p_n_entity_type=9739119031'
SHOWS = 'p_n_entity_type=9739120031'
GENRES = {'p_n_theme_browse-bin=1': 'Drama', 'p_n_theme_browse-bin=2': 'Science-Fiction'}


def service_token(applied):
    query = '&'.join(sorted(applied)).encode('utf-8')
    return 'v0_' + base64.urlsafe_b64encode(query).decode('ascii').rstrip('=')


def applied_filters(query):
    token = query.get('serviceToken')
    if not token:
        return set()
    encoded = token[3:]
    decoded = base64.urlsafe_b64decode(encoded + '=' * (-len(encoded) % 4)).decode('utf-8')
    return set(decoded.split('&')) if decoded else set()


class FakeCatalogue:
    """Amazon's search for every title, narrowed down by the filters it applies."""

    def __init__(self, total=30):
        #: The filters applied to a search without any.
        self.applied_first = set()
        #: Each filter's key, whether it is inclusive, and its values with their names.
        self.filters = [('p_n_ways_to_watch', False, {ALL_VIDEOS: 'All videos', PRIME: 'In Prime'}),
                        ('p_n_entity_type', True, {MOVIES: 'Movies', SHOWS: 'Shows'}),
                        ('p_n_theme_browse-bin', False, GENRES)]
        self.total = total
        self.first_page_size = 20

    def search(self, query):
        applied = applied_filters(query) or set(self.applied_first)
        return {'refineModel': {'filters': [self._filter(key, inclusive, items, applied)
                                            for key, inclusive, items in self.filters]},
                'titles': [{'collectionItemList': self._items(applied, 0, self.first_page_size),
                            'paginationModel': self._pagination(applied, self.first_page_size)}]}

    def search_next(self, query):
        applied = applied_filters(query)
        start = int(query['startIndex'])
        size = int(query['pageSize'])
        return {'collectionItemList': self._items(applied, start, size),
                'paginationModel': self._pagination(applied, start + size)}

    def _filter(self, key, inclusive, items, applied):
        def chosen(value):
            others = {other for other in applied if not other.startswith(key + '=')}
            # Choosing an applied inclusive filter lifts it.
            return others if inclusive and value in applied else others | {value}

        return {'filterKey': key, 'refineCollection': [
            {'text': text, 'currentlyApplied': value in applied,
             'action': {'pageContext': {'parameters': {
                 'serviceToken': service_token(chosen(value)), 'pageType': 'search',
                 'pageId': 'default', 'swiftId': None}}}}
            for value, text in items.items()]}

    def _items(self, applied, start, size):
        genre = next((GENRES[value] for value in applied if value in GENRES), 'Any')
        return [{'model': title_model('t{}'.format(number), '{} {:03}'.format(genre, number))}
                for number in range(start, min(start + size, self.total))]

    def _pagination(self, applied, start):
        if start >= self.total:
            return None
        return {'parameters': {'serviceToken': service_token(applied), 'startIndex': start,
                               'swiftId': 'swift', 'pageType': 'search', 'pageId': 'default'}}


class CatalogueTestCase(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()
        self.catalogue = FakeCatalogue()
        self.amazon.pages[api.SEARCH] = self.catalogue.search
        self.amazon.pages[api.SEARCH_NEXT] = self.catalogue.search_next

    def searches(self):
        return self.amazon.pages_sent(api.SEARCH)


class GenresTest(CatalogueTestCase):

    def test_all_titles_come_first_then_the_genres(self):
        items = self.dispatch('movies')
        self.assertEqual([(url, list_item.label) for url, list_item, is_folder in items], [
            (support.BASE_URL + 'movies/all/', 'L30209'),
            (support.BASE_URL + 'movies/genre/?name=Drama', 'Drama'),
            (support.BASE_URL + 'movies/genre/?name=Science-Fiction', 'Science-Fiction')])
        self.assertEqual(support.PLUGIN_STATE['category'], 'L30207')

    def test_every_title_is_narrowed_down_to_movies_in_prime(self):
        self.dispatch('movies')
        searches = self.searches()
        self.assertEqual([request.query['phrase'] for request in searches], ['*'] * 3)
        self.assertEqual(applied_filters(searches[-1].query), {PRIME, MOVIES})

    def test_shows_are_narrowed_down_to_shows(self):
        self.dispatch('shows')
        self.assertEqual(applied_filters(self.searches()[-1].query), {PRIME, SHOWS})
        self.assertEqual(support.PLUGIN_STATE['category'], 'L30208')

    def test_a_filter_applied_already_is_kept(self):
        self.catalogue.applied_first = {PRIME}
        self.dispatch('movies')
        self.assertEqual(len(self.searches()), 2)
        self.assertEqual(applied_filters(self.searches()[-1].query), {PRIME, MOVIES})

    def test_a_missing_filter_is_reported(self):
        self.catalogue.filters = self.catalogue.filters[1:]
        self.dispatch('movies')
        self.assertFalse(support.PLUGIN_STATE['succeeded'])
        self.assertEqual(support.NOTIFICATIONS, ['L30125'])

    def test_the_way_into_the_catalogue_is_kept_for_an_hour(self):
        now = [time.time()]
        clock = types.SimpleNamespace(time=lambda: now[0])
        with mock.patch.object(addon, 'time', clock):
            self.dispatch('movies')
            self.dispatch('movies/genre', '?name=Drama')
            self.assertEqual(len(self.searches()), 4)
            now[0] += 3601
            self.dispatch('movies')
            self.assertEqual(len(self.searches()), 7)

    def test_the_way_into_the_catalogue_is_kept_per_language(self):
        self.dispatch('movies')
        support.LANGUAGE[0] = 'en'
        self.dispatch('movies')
        self.assertEqual(len(self.searches()), 6)
        self.dispatch('shows')
        self.assertEqual(len(self.searches()), 9)


class TitlesTest(CatalogueTestCase):

    def test_a_genre_lists_its_titles_in_prime(self):
        items = self.dispatch('shows/genre', '?name=Science-Fiction')
        self.assertEqual(applied_filters(self.searches()[-1].query),
                         {PRIME, SHOWS, 'p_n_theme_browse-bin=2'})
        self.assertEqual(items[0][1].label, 'Science-Fiction 000')
        self.assertEqual(support.PLUGIN_STATE['category'], 'Science-Fiction')

    def test_all_titles_are_listed_without_genre(self):
        items = self.dispatch('movies/all')
        self.assertEqual(applied_filters(self.searches()[-1].query), {PRIME, MOVIES})
        self.assertEqual(items[0][1].label, 'Any 000')
        self.assertEqual(support.PLUGIN_STATE['category'], 'L30209')

    def test_further_pages_are_loaded_up_to_the_most_titles_listed(self):
        self.catalogue.total = 500
        items = self.dispatch('movies/all')
        self.assertEqual(len(items), 120)
        next_pages = self.amazon.pages_sent(api.SEARCH_NEXT)
        self.assertEqual([request.query['startIndex'] for request in next_pages],
                         ['20', '60', '100'])
        for request in next_pages:
            self.assertEqual(request.query['phrase'], '*')
            self.assertEqual(request.query['pageSize'], '40')

    def test_loading_stops_at_the_last_page(self):
        self.catalogue.total = 50
        items = self.dispatch('movies/all')
        self.assertEqual(len(items), 50)
        self.assertEqual(len(self.amazon.pages_sent(api.SEARCH_NEXT)), 1)

    def test_titles_are_sorted_by_title(self):
        self.dispatch('movies/all')
        self.assertEqual(support.PLUGIN_STATE['sort_methods'], ['title', 'unsorted'])

    def test_search_results_keep_amazons_order(self):
        self.dispatch('search/results', '?q=dune')
        self.assertEqual(support.PLUGIN_STATE['sort_methods'], ['unsorted', 'title'])
