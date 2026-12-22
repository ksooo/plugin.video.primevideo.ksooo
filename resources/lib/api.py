# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Prime Video's API for its Android app: pages of titles and playback resources."""

import base64
from collections import namedtuple
from concurrent.futures import ThreadPoolExecutor
import re
from urllib.parse import urlencode

from . import account as account_module
from . import addon
from . import http

PAGE_PATH = '/cdp/mobile/getDataByTransform/v1/'
SEARCH = 'dv-android/search/searchInitial/v3.js'
SEARCH_NEXT = 'dv-android/search/searchNext/v3.js'
DETAILS = 'android/atf/v3.jstl'

LANDING_PATH = '/cdp/switchblade/android/getDataByJvmTransform/v1/'
LANDING = 'dv-android/landing/initial/v1.kt'
LANDING_NEXT = 'dv-android/landing/next/v1.kt'
HOME = {'pageType': 'home', 'pageId': 'home'}
LANDING_PAGE_SIZE = 20
#: How many further pages of the home page are searched for the continue watching row.
MAX_LANDING_NEXT_PAGES = 3
CONTINUE_WATCHING_TAG = 'watchNextCarousel'

#: The search phrase that finds every title; the catalogue narrows it down with filters.
EVERY_TITLE = '*'

#: Keys of the search's filters, and the values of those for titles in Prime, movies and shows.
GENRE_FILTER = 'p_n_theme_browse-bin'
WAYS_TO_WATCH_FILTER = 'p_n_ways_to_watch'
CATEGORY_FILTER = 'p_n_entity_type'
IN_PRIME = b'p_n_ways_to_watch=7448695031'
MOVIES = b'p_n_entity_type=9739119031'
SHOWS = b'p_n_entity_type=9739120031'

SEARCH_PAGE_SIZE = 40

PLAYBACK_PATH = '/cdp/catalog/GetPlaybackResources'
PROGRESS_PATH = '/cdp/usage/UpdateStream'

MOVIE = 'MOVIE'
SEASON = 'SEASON'
SERIES = 'SERIES'

#: The width of episode stills Amazon is asked for.
STILL_WIDTH = 1280

Title = namedtuple('Title', 'id content_type name plot runtime_seconds release_ms rating poster fanart '
                            'in_prime')
Season = namedtuple('Season', 'id number')
Episode = namedtuple('Episode', 'id show_name season number name plot runtime_seconds release_ms rating '
                                'thumb poster fanart position_seconds watched')
#: A title of the continue watching row, and the movie or episode of it to play from position.
#: episode holds the details of the episode to play, None for a movie or if it is not found.
Resumable = namedtuple('Resumable', 'title play_id position_seconds episode')
#: A season of a show with its episodes, and the other seasons of the show in Prime.
Details = namedtuple('Details', 'show_name season_id seasons episodes')
Playback = namedtuple('Playback', 'manifest_url license_url subtitles skips')
#: A part of a title to skip, such as INTRO or RECAP, in seconds.
Skip = namedtuple('Skip', 'kind start_seconds end_seconds')
#: language is a tag such as 'de-de'; forced subtitles translate only what is not spoken in it.
Subtitle = namedtuple('Subtitle', 'language name url forced impaired')
#: The request parameters for all titles of a catalogue in Prime, and for those of each genre.
Catalogue = namedtuple('Catalogue', 'all_params genres')
Genre = namedtuple('Genre', 'name params')


class ApiError(Exception):
    """Amazon refused a request or answered in an unexpected way."""


class Client:
    """Requests on behalf of the signed-in account."""

    def __init__(self, account):
        self._account = account

    def catalogue(self, kind):
        """Return how to list the movies (MOVIES) or shows (SHOWS) in Prime, all or by genre.

        Unlike Amazon's browse pages, which list each season on its own, a
        search lists whole shows. Searching for every title and filtering it
        down leads to all titles of the kind in Prime and to their genres.
        """
        params = {'phrase': EVERY_TITLE}
        page = self._page(SEARCH, params)
        for filter_key, value in ((WAYS_TO_WATCH_FILTER, IN_PRIME), (CATEGORY_FILTER, kind)):
            item = next((item for item in _filter_items(page, filter_key)
                         if value in _service_token(item)), None)
            if item is None:
                raise ApiError('no filter {}'.format(value))
            # Choosing an inclusive filter that is applied lifts it.
            if not item.get('currentlyApplied'):
                params = dict(_action_params(item['action']), phrase=EVERY_TITLE)
                page = self._page(SEARCH, params)
        return Catalogue(all_params=params,
                         genres=[Genre(name=item['text'],
                                       params=dict(_action_params(item['action']), phrase=EVERY_TITLE))
                                 for item in _filter_items(page, GENRE_FILTER)])

    def browse(self, params, count):
        """Return up to count titles of a catalogue, loading further pages as needed."""
        page = self._page(SEARCH, params)
        titles = [_title(item['model']) for collection in page.get('titles', [])
                  for item in collection.get('collectionItemList', [])
                  if 'linkAction' in item.get('model', {})]
        pagination = next((collection.get('paginationModel') for collection in page.get('titles', [])
                           if collection.get('paginationModel')), None)
        while pagination and len(titles) < count:
            page = self._page(SEARCH_NEXT, dict(_present(pagination['parameters']),
                                                phrase=params['phrase'], pageSize=SEARCH_PAGE_SIZE))
            titles.extend(_title(item['model']) for item in page.get('collectionItemList', [])
                          if 'linkAction' in item.get('model', {}))
            pagination = page.get('paginationModel')
        return titles[:count]

    def search(self, phrase):
        return self._titles(SEARCH, {'phrase': phrase})

    def details(self, title_id):
        """Return the details of a season, or of the latest season of a show."""
        page = self._page(DETAILS, {'itemId': title_id, 'capabilities': ''})
        try:
            show_name = page['show']['title']
            season = page['selectedSeason']
        except KeyError as error:
            raise ApiError('no details: {}'.format(page)) from error
        seasons = [Season(id=item['titleId'], number=item['seasonNumber'])
                   for item in page.get('seasons', []) if item.get('badges', {}).get('prime')]
        # Episode 0 is the trailer of the season; without playback actions an episode is not in Prime.
        episodes = [_episode(item, show_name, season) for item in page.get('episodes', [])
                    if item.get('episodeNumber') and item.get('playbackActions')]
        return Details(show_name=show_name, season_id=season['titleId'], seasons=seasons,
                       episodes=episodes)

    def continue_watching(self):
        """Return the titles of the home page's continue watching row, in Amazon's order."""
        page = self._page(LANDING, HOME, LANDING_PATH)
        for next_pages in range(MAX_LANDING_NEXT_PAGES + 1):
            row = next((collection for collection in page.get('collections', [])
                        if CONTINUE_WATCHING_TAG in (collection.get('tags') or [])), None)
            if row is not None:
                return self._resumables([
                    item['model'] for item in row.get('collectionItemList', [])
                    if 'playbackLinkAction' in item.get('model', {}).get('cardDecoration', {})])
            pagination = page.get('paginationModel')
            if not pagination or next_pages == MAX_LANDING_NEXT_PAGES:
                break
            page = self._page(LANDING_NEXT, dict(
                _present(pagination['pageContext']['parameters']),
                startIndex=pagination['startIndex'], swiftId=pagination['id'],
                pageSize=LANDING_PAGE_SIZE), LANDING_PATH)
        return []

    def _resumables(self, cards):
        """Return the titles of the cards with the details of what each plays."""
        if not cards:
            return []
        # Renewed here, the access token is not renewed by each of the parallel requests.
        self._auth_headers()
        with ThreadPoolExecutor(len(cards)) as pool:
            pages = list(pool.map(lambda card: self._page(DETAILS, {
                'itemId': _play_id(card), 'capabilities': ''}), cards))
        return [_resumable(card, page) for card, page in zip(cards, pages)]

    def playback_resources(self, title_id):
        """Return a title's manifest and license URLs, its subtitles and its parts to skip."""
        response = self._request(self._playback_url(
            title_id, 'PlaybackUrls,SubtitleUrls,ForcedNarratives,TransitionTimecodes'), data='')
        if 'errorsByResource' in response or 'error' in response:
            raise ApiError('no playback resources: {}'.format(
                response.get('errorsByResource') or response.get('error')))
        playback_urls = response['playbackUrls']
        url_sets = playback_urls['urlSets']
        url_set = url_sets.get(playback_urls.get('defaultUrlSetId')) or next(iter(url_sets.values()))
        subtitles = ([_subtitle(item, forced=False) for item in response.get('subtitleUrls', [])]
                     + [_subtitle(item, forced=True)
                        for item in response.get('forcedNarratives', [])])
        skips = [Skip(kind=element['elementType'], start_seconds=element['startTimecodeMs'] / 1000,
                      end_seconds=element['endTimecodeMs'] / 1000)
                 for element in (response.get('transitionTimecodes') or {}).get('skipElements', [])]
        return Playback(manifest_url=url_set['urls']['manifest']['url'],
                        license_url=self._playback_url(title_id, 'Widevine2License'),
                        subtitles=subtitles, skips=skips)

    def report_progress(self, title_id, event, position_seconds):
        """Report a playback's event, 'START', 'PLAY' or 'STOP', at a position to the account.

        Returns the seconds Amazon wants to pass until the next report, None if
        it names none.
        """
        query = dict(self._title_query(title_id), event=event, timecode=int(position_seconds))
        response = self._request('{}{}?{}'.format(self._account.atv_url, PROGRESS_PATH,
                                                  urlencode(query)), data='')
        message = response.get('message') or {}
        if message.get('statusCode') != 'SUCCESS':
            raise ApiError('progress not taken: {}'.format(response))
        return (message.get('body') or {}).get('statusCallbackIntervalSeconds')

    def license_headers(self):
        return dict(self._auth_headers(), **{'Content-Type': 'application/x-www-form-urlencoded'})

    def _titles(self, transform, params):
        return [_title(item['model'])
                for collection in self._page(transform, params).get('titles', [])
                for item in collection.get('collectionItemList', [])
                if 'linkAction' in item.get('model', {})]

    def _page(self, transform, params, path=PAGE_PATH):
        query = dict(params, **{
            'deviceTypeID': account_module.DEVICE_TYPE, 'deviceID': self._account.serial,
            'firmware': 'fmw:30-app:3.0.351.3955', 'softwareVersion': '351',
            'priorityLevel': '2', 'swiftPriorityLevel': 'critical', 'format': 'json',
            'version': '1', 'featureScheme': 'mobile-android-features-v13-hdr',
            'screenWidth': 'sw1600dp', 'osLocale': addon.locale(), 'uxLocale': addon.locale(),
            'supportsPKMZ': 'false', 'supportsCategories': 'true',
            'isLiveEventsV2OverrideEnabled': 'true'})
        response = self._request('{}{}{}?{}'.format(self._account.atv_url, path, transform,
                                                    urlencode(query)))
        if 'resource' not in response:
            raise ApiError('no page: {}'.format(response.get('metadata', response)))
        return response['resource']

    def _playback_url(self, title_id, resources):
        query = dict(self._title_query(title_id), **{
            'resourceUsage': 'ImmediateConsumption', 'consumptionType': 'Streaming',
            'deviceDrmOverride': 'CENC', 'deviceStreamingTechnologyOverride': 'DASH',
            'deviceProtocolOverride': 'Https', 'deviceBitrateAdaptationsOverride': 'CVBR,CBR',
            'audioTrackId': 'all', 'languageFeature': 'MLFv2', 'videoMaterialType': 'Feature',
            'desiredResources': resources, 'supportedDRMKeyScheme': 'DUAL_KEY',
            'deviceVideoCodecOverride': 'H264,H265'})
        if 'SubtitleUrls' in resources:
            query['subtitleFormat'] = 'TTMLv2'
        # Amazon grants HD and UHD licenses to Widevine L1 only.
        if addon.widevine_security_level() == 'L1':
            query['deviceVideoQualityOverride'] = 'UHD'
            query['deviceHdrFormatsOverride'] = _hdr_formats()
        else:
            query['deviceVideoQualityOverride'] = 'SD'
        return '{}{}?{}'.format(self._account.atv_url, PLAYBACK_PATH, urlencode(query))

    def _title_query(self, title_id):
        return {'asin': title_id, 'deviceTypeID': account_module.DEVICE_TYPE,
                'deviceID': self._account.serial, 'marketplaceID': self._account.marketplace,
                'firmware': '1', 'format': 'json', 'version': '2', 'gascEnabled': 'true'}

    def _auth_headers(self):
        token = self._account.access_token()
        if token is None:
            raise ApiError('no access token')
        return {'Authorization': 'Bearer ' + token, 'x-gasc-enabled': 'true',
                'X-Requested-With': account_module.APP_NAME}

    def _request(self, url, data=None):
        addon.log('requesting {}'.format(url.split('?')[0]))
        return http.request_json(url, headers=self._auth_headers(), data=data)


def _hdr_formats():
    kodi_types = addon.supported_hdr_types()
    formats = [amazon for kodi, amazon in (('Dolby Vision', 'DolbyVision'), ('HDR10', 'Hdr10'))
               if kodi in kodi_types]
    return ','.join(formats) or 'None'


def _title(model):
    images = model.get('titleImageUrls') or {}
    runtime = model.get('runtimeMillis')
    return Title(id=model['linkAction']['titleId'],
                 content_type=model.get('contentType', ''),
                 name=model.get('title', ''),
                 plot=model.get('synopsis', ''),
                 runtime_seconds=runtime // 1000 if runtime else 0,
                 release_ms=model.get('publicReleaseDate'),
                 rating=model.get('regulatoryRating') or model.get('amazonMaturityRating') or '',
                 poster=images.get('BOX_ART') or images.get('COVER', ''),
                 fanart=model.get('heroImageUrl', ''),
                 in_prime=bool(model.get('showPrimeEmblem')))


def _episode(item, show_name, season):
    release = item.get('releaseDate')
    position = item.get('timecodeSeconds') or 0
    completed_after = item.get('completedAfterSeconds')
    watched = bool(position and completed_after and position >= completed_after)
    return Episode(id=item['titleId'],
                   show_name=show_name,
                   season=item.get('seasonNumber', season.get('seasonNumber', 0)),
                   number=item['episodeNumber'],
                   name=item.get('title', ''),
                   plot=item.get('synopsis', ''),
                   runtime_seconds=item.get('runtimeSeconds') or 0,
                   release_ms=release if isinstance(release, int) else None,
                   rating=item.get('regulatoryRating') or item.get('amazonMaturityRating') or '',
                   thumb=_resized(item.get('titleImageUrl169', ''), STILL_WIDTH),
                   poster=season.get('titleImageUrl', ''),
                   fanart=season.get('detailPageHeroImageUrl', ''),
                   position_seconds=0 if watched else position,
                   watched=watched)


def _play_id(card):
    return card['cardDecoration']['playbackLinkAction']['titleId']


def _resumable(card, page):
    """Return a card of the continue watching row with the details page of what it plays."""
    title = _title(card)
    play_id = _play_id(card)
    position = (card['cardDecoration']['playbackLinkAction'].get('resumeTimecodeMillis') or 0) // 1000
    if title.content_type == MOVIE:
        title = title._replace(plot=page.get('synopsis') or title.plot,
                               fanart=page.get('detailPageHeroImageUrl') or title.fanart)
        return Resumable(title=title, play_id=play_id, position_seconds=position, episode=None)
    # The details page of an episode lists all episodes of its season.
    item = next((item for item in page.get('episodes', []) if item.get('titleId') == play_id), None)
    episode = None
    if item is not None and 'show' in page:
        episode = _episode(item, page['show']['title'], page.get('selectedSeason') or {})
    return Resumable(title=title, play_id=play_id, position_seconds=position, episode=episode)


def _subtitle(item, forced):
    return Subtitle(language=item['languageCode'], name=item.get('displayName', ''),
                    url=item['url'], forced=forced, impaired=item.get('type') == 'sdh')


def _resized(image_url, width):
    """Return the URL of the image in the given width, without the badges Amazon draws onto it."""
    if not image_url:
        return ''
    base, extension = re.match(r'(.+?)(?:\._[^/]*_)?\.(\w+)$', image_url).groups()
    return '{}._UX{}_.{}'.format(base, width, extension)


def _filter_items(page, filter_key):
    for refine_filter in (page.get('refineModel') or {}).get('filters', []):
        if refine_filter.get('filterKey') == filter_key:
            return refine_filter.get('refineCollection', [])
    return []


def _action_params(action):
    return _present(action['pageContext']['parameters'])


def _present(params):
    return {key: value for key, value in params.items() if value is not None}


def _service_token(item):
    """Return the decoded service token of a filter, which holds the catalogue query."""
    token = item['action']['pageContext']['parameters'].get('serviceToken') or ''
    encoded = token.split('_', 1)[-1]
    try:
        return base64.urlsafe_b64decode(encoded + '=' * (-len(encoded) % 4))
    except ValueError:
        return b''
