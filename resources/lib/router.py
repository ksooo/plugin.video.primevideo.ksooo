# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Routing of plugin calls.

Every listing and every action has a path of its own below the add-on root,
ending in a slash, e.g. plugin://plugin.video.primevideo.ksooo/play/?id=<id>.
Kodi stores resume points and play counts under these URLs, so the URL of a
title must never change.
"""

import base64
import json
import time
from urllib.parse import parse_qsl
from urllib.parse import urlencode
from urllib.parse import urlsplit

import xbmc
import xbmcgui
import xbmcplugin

from . import account
from . import addon
from . import api
from . import http
from . import manifest
from . import progress
from . import search
from . import skip
from .manifestserver import ManifestServer

#: The most titles listed for a catalogue or a genre.
TITLE_COUNT = 120

#: How long the way into the catalogues is kept: finding it takes several requests.
CATALOGUE_FILE = 'catalogue.json'
CATALOGUE_MAX_AGE_SECONDS = 60 * 60

#: The catalogue below the routes 'movies' and 'shows'.
CATALOGUES = {'movies': api.MOVIES, 'shows': api.SHOWS}

#: Kodi labels plugin items with their title; an episode gets its number in front, e.g.
#: 7x01, and in a list of movies and episodes of various shows also its show.
EPISODE_LABEL = '[%H ]%T'
CONTINUE_WATCHING_LABEL = '[%Z – ][%H ]%T'

#: Item properties for the changes in Kodi that cannot be passed on to Amazon, keeping Kodi
#: from offering them while playback is synced.
UNSYNCABLE_CHANGES = ('SupportsMarkWatched', 'SupportsMarkUnwatched',
                      'SupportsResetResumePoint')

#: ISA fetches the manifest right after the URL is resolved.
MANIFEST_TIMEOUT_SECONDS = 30


class Router:
    """Dispatches a single plugin invocation."""

    def __init__(self, argv):
        self._route = urlsplit(argv[0]).path.strip('/')
        self._handle = int(argv[1])
        self._params = dict(parse_qsl(argv[2].lstrip('?')))

    def dispatch(self):
        """Execute the action requested by the caller."""
        handler = _ROUTES.get(self._route)
        if handler is None:
            addon.log_error('unknown route: {}'.format(self._route))
            xbmcplugin.endOfDirectory(self._handle, succeeded=False)
            return
        handler(self)

    def _list_root(self):
        # Signing in right here, Kodi shows the menu once it succeeded.
        if account.load() is None and not account.sign_in():
            xbmcplugin.endOfDirectory(self._handle, succeeded=False)
            return
        items = []
        if addon.get_bool_setting(addon.SETTING_SYNC):
            items.append(_folder_item(addon.localize(30210), 'continue'))
        items += [_folder_item(addon.localize(30207), 'movies'),
                  _folder_item(addon.localize(30208), 'shows'),
                  _folder_item(addon.localize(30201), 'search')]
        xbmcplugin.addDirectoryItems(self._handle, items, len(items))
        xbmcplugin.endOfDirectory(self._handle)

    def _list_continue_watching(self):
        resumables = self._fetch(lambda client: client.continue_watching())
        if resumables is None:
            return
        sync = addon.get_bool_setting(addon.SETTING_SYNC)
        items = [_resumable_item(resumable, sync) for resumable in resumables]
        self._finish(addon.localize(30210), 'videos', items, xbmcplugin.SORT_METHOD_UNSORTED,
                     cache=False, label_mask=CONTINUE_WATCHING_LABEL)

    def _list_catalogue(self):
        """Show the folders of all titles and of each genre. Route: movies or shows."""
        catalogue = self._fetch(lambda client: self._catalogue(client, self._route))
        if catalogue is None:
            return
        items = [_folder_item(addon.localize(30209), self._route + '/all')]
        items.extend(_folder_item(name, self._route + '/genre', name=name)
                     for name in catalogue['genres'])
        xbmcplugin.setPluginCategory(self._handle, addon.localize(
            30207 if self._route == 'movies' else 30208))
        xbmcplugin.addDirectoryItems(self._handle, items, len(items))
        xbmcplugin.endOfDirectory(self._handle)

    def _list_catalogue_titles(self):
        """Show all titles of a catalogue, or those of a genre. Parameter of a genre: name."""
        catalogue_route, selection = self._route.split('/')
        genre = self._params.get('name')

        def fetch(client):
            catalogue = self._catalogue(client, catalogue_route)
            params = catalogue['all'] if selection == 'all' else catalogue['genres'][genre]
            return client.browse(params, TITLE_COUNT)

        # Amazon's order is that of a search for every title, which means nothing here.
        self._list_titles(genre or addon.localize(30209), fetch, by_title=True)

    @staticmethod
    def _catalogue(client, route):
        """Return the request parameters of all titles and of each genre, kept for a while."""
        kind = CATALOGUES[route]

        def fetch():
            catalogue = client.catalogue(kind)
            return {'all': catalogue.all_params,
                    'genres': {genre.name: genre.params for genre in catalogue.genres}}

        return addon.cached(CATALOGUE_FILE, '{} {}'.format(kind, addon.locale()),
                            CATALOGUE_MAX_AGE_SECONDS, fetch)

    def _list_search(self):
        items = [_action_item(addon.localize(30204), 'search/new', 'DefaultAddonsSearch.png'),
                 _folder_item(addon.localize(30203), 'search/recent')]
        xbmcplugin.setPluginCategory(self._handle, addon.localize(30201))
        xbmcplugin.addDirectoryItems(self._handle, items, len(items))
        xbmcplugin.endOfDirectory(self._handle)

    def _new_search(self):
        query = addon.ask_text(addon.localize(30201))
        if query:
            # The results have a URL of their own, so that going back to them does not ask again.
            xbmc.executebuiltin('Container.Update({})'.format(_url('search/results', q=query)))

    def _list_recent_searches(self):
        items = [_search_item(query) for query in search.recent()]
        xbmcplugin.setPluginCategory(self._handle, addon.localize(30203))
        xbmcplugin.addDirectoryItems(self._handle, items, len(items))
        xbmcplugin.endOfDirectory(self._handle, cacheToDisc=False)

    def _list_search_results(self):
        query = self._params['q']
        search.remember(query)
        self._list_titles(query, lambda client: client.search(query))

    def _forget_search(self):
        if addon.confirm(addon.localize(30206)):
            search.forget(self._params['q'])
            xbmc.executebuiltin('Container.Refresh')

    def _list_titles(self, category, fetch, by_title=False):
        titles = self._fetch(fetch)
        if titles is None:
            return
        sync = addon.get_bool_setting(addon.SETTING_SYNC)
        items = []
        for title in titles:
            if not title.in_prime:
                continue
            if title.content_type == api.MOVIE:
                items.append(_movie_item(title, sync))
            elif title.content_type in (api.SERIES, api.SEASON):
                items.append(_show_item(title))
        sort_methods = [xbmcplugin.SORT_METHOD_UNSORTED, xbmcplugin.SORT_METHOD_TITLE]
        if by_title:
            sort_methods.reverse()
        self._finish(category, 'videos', items, *sort_methods)

    def _list_show(self):
        details = self._fetch(lambda client: client.details(self._params['id']))
        if details is None:
            return
        # Like Kodi's library, a show with a single season lists its episodes right away.
        if len(details.seasons) == 1:
            self._list_episodes(details.seasons[0].id, details)
            return
        items = [_season_item(details.show_name, season) for season in details.seasons]
        self._finish(details.show_name, 'seasons', items, xbmcplugin.SORT_METHOD_UNSORTED,
                     xbmcplugin.SORT_METHOD_LABEL)

    def _list_season(self):
        self._list_episodes(self._params['id'])

    def _list_episodes(self, season_id, details=None):
        if details is None or details.season_id != season_id:
            details = self._fetch(lambda client: client.details(season_id))
            if details is None:
                return
        sync = addon.get_bool_setting(addon.SETTING_SYNC)
        items = [_episode_item(episode, sync) for episode in details.episodes]
        self._finish(details.show_name, 'episodes', items, xbmcplugin.SORT_METHOD_UNSORTED,
                     xbmcplugin.SORT_METHOD_EPISODE, label_mask=EPISODE_LABEL)

    def _fetch(self, fetch):
        """Return what fetch returns for a client of the account, None if that failed."""
        try:
            return fetch(api.Client(account.load()))
        except (api.ApiError, http.RequestError) as error:
            addon.log_error(str(error))
            addon.notify(addon.localize(30125))
            xbmcplugin.endOfDirectory(self._handle, succeeded=False)
            return None

    def _finish(self, category, content, items, *sort_methods, cache=True, label_mask=''):
        """Show the items, sorted by the first of the sort methods."""
        xbmcplugin.setPluginCategory(self._handle, category)
        xbmcplugin.setContent(self._handle, content)
        xbmcplugin.addDirectoryItems(self._handle, items, len(items))
        for sort_method in sort_methods:
            xbmcplugin.addSortMethod(self._handle, sort_method, label_mask)
        xbmcplugin.endOfDirectory(self._handle, cacheToDisc=cache)

    def _play(self):
        client = api.Client(account.load())
        try:
            playback = client.playback_resources(self._params['id'])
            license_headers = client.license_headers()
            mpd = http.request_text(playback.manifest_url)
        except (api.ApiError, http.RequestError) as error:
            addon.log_error(str(error))
            addon.notify(addon.localize(30126))
            xbmcplugin.setResolvedUrl(self._handle, False, xbmcgui.ListItem())
            return
        server = ManifestServer(manifest.with_subtitles(manifest.with_audio_flags(mpd),
                                                        playback.manifest_url, playback.subtitles))
        list_item = xbmcgui.ListItem(path=server.url, offscreen=True)
        list_item.setMimeType('application/dash+xml')
        list_item.setContentLookup(False)
        list_item.setProperty('inputstream', 'inputstream.adaptive')
        list_item.setProperty('inputstream.adaptive.drm', json.dumps({'com.widevine.alpha': {'license': {
            'server_url': playback.license_url,
            'req_headers': urlencode(license_headers),
            'req_data': base64.b64encode(b'widevine2Challenge={CHA-B64U}').decode('ascii'),
            'unwrapper': 'json,base64',
            'unwrapper_params': {'path_data': 'widevine2License/license'}}}}))
        xbmcplugin.setResolvedUrl(self._handle, True, list_item)
        if not server.serve(MANIFEST_TIMEOUT_SECONDS, xbmc.Monitor().abortRequested):
            addon.log_error('the manifest was never fetched')
            return
        skipper = skip.Skipper(playback.skips, xbmc.Player())
        try:
            progress.follow(client, self._params['id'], server.url, skipper.update,
                            report=addon.get_bool_setting(addon.SETTING_SYNC))
        finally:
            skipper.close()

    def _sign_in(self):
        account.sign_in()

    def _sign_out(self):
        account.sign_out()


def _url(route, **params):
    return 'plugin://{}/{}/{}'.format(addon.ADDON_ID, route,
                                      '?' + urlencode(params) if params else '')


def _folder_item(label, route, **params):
    list_item = xbmcgui.ListItem(label=label, offscreen=True)
    list_item.setIsFolder(True)
    list_item.setArt({'icon': 'DefaultFolder.png'})
    return _url(route, **params), list_item, True


def _action_item(label, route, icon):
    """An entry that runs an action instead of opening a folder.

    Unlike a folder, the action can send Kodi elsewhere with Container.Update.
    """
    list_item = xbmcgui.ListItem(label=label, offscreen=True)
    list_item.setIsFolder(False)
    list_item.setArt({'icon': icon})
    return _url(route), list_item, False


def _search_item(query):
    list_item = xbmcgui.ListItem(label=query, offscreen=True)
    list_item.setIsFolder(True)
    list_item.setArt({'icon': 'DefaultFolder.png'})
    list_item.addContextMenuItems([(addon.localize(30205), 'RunPlugin({})'.format(
        _url('search/forget', q=query)))])
    return _url('search/results', q=query), list_item, True


def _movie_item(title, sync):
    """A movie, with sync not to be marked or reset in Kodi."""
    list_item = xbmcgui.ListItem(label=title.name, offscreen=True)
    list_item.setProperty('IsPlayable', 'true')
    _deny_unsyncable_changes(list_item, sync)
    list_item.setArt({'poster': title.poster, 'thumb': title.poster, 'fanart': title.fanart})
    tag = list_item.getVideoInfoTag()
    tag.setMediaType('movie')
    tag.setTitle(title.name)
    tag.setPlot(title.plot)
    tag.setDuration(title.runtime_seconds)
    tag.setMpaa(title.rating)
    if title.release_ms:
        tag.setPremiered(time.strftime('%Y-%m-%d', time.gmtime(title.release_ms / 1000)))
    return _url('play', id=title.id), list_item, False


def _resumable_item(resumable, sync):
    """A title of the continue watching row, playing the movie or the episode due.

    With sync, it has Amazon's position."""
    if resumable.episode is not None:
        return _episode_item(resumable.episode, sync)
    title = resumable.title
    url, list_item, is_folder = _movie_item(title._replace(id=resumable.play_id), sync)
    tag = list_item.getVideoInfoTag()
    if title.content_type != api.MOVIE:
        tag.setMediaType('episode')
    if sync and resumable.position_seconds:
        tag.setResumePoint(resumable.position_seconds, title.runtime_seconds)
    return url, list_item, is_folder


def _show_item(title):
    """A show or a single season of it, as Amazon lists either."""
    list_item = xbmcgui.ListItem(label=title.name, offscreen=True)
    list_item.setIsFolder(True)
    list_item.setArt({'poster': title.poster, 'thumb': title.poster, 'fanart': title.fanart})
    tag = list_item.getVideoInfoTag()
    tag.setMediaType('tvshow' if title.content_type == api.SERIES else 'season')
    tag.setTitle(title.name)
    tag.setPlot(title.plot)
    tag.setMpaa(title.rating)
    route = 'show' if title.content_type == api.SERIES else 'season'
    return _url(route, id=title.id), list_item, True


def _season_item(show_name, season):
    list_item = xbmcgui.ListItem(label=addon.localize(30202).format(season.number), offscreen=True)
    list_item.setIsFolder(True)
    tag = list_item.getVideoInfoTag()
    tag.setMediaType('season')
    tag.setTvShowTitle(show_name)
    tag.setSeason(season.number)
    return _url('season', id=season.id), list_item, True


def _episode_item(episode, sync):
    """An episode, with sync with Amazon's position and watched state, not to be changed in Kodi."""
    list_item = xbmcgui.ListItem(label=episode.name, offscreen=True)
    list_item.setProperty('IsPlayable', 'true')
    _deny_unsyncable_changes(list_item, sync)
    list_item.setArt({'thumb': episode.thumb, 'poster': episode.poster, 'fanart': episode.fanart})
    tag = list_item.getVideoInfoTag()
    tag.setMediaType('episode')
    tag.setTitle(episode.name)
    tag.setTvShowTitle(episode.show_name)
    tag.setSeason(episode.season)
    tag.setEpisode(episode.number)
    tag.setPlot(episode.plot)
    tag.setDuration(episode.runtime_seconds)
    tag.setMpaa(episode.rating)
    if episode.release_ms:
        tag.setFirstAired(time.strftime('%Y-%m-%d', time.gmtime(episode.release_ms / 1000)))
    if sync:
        if episode.watched:
            tag.setPlaycount(1)
        elif episode.position_seconds:
            tag.setResumePoint(episode.position_seconds, episode.runtime_seconds)
    return _url('play', id=episode.id), list_item, False


def _deny_unsyncable_changes(list_item, sync):
    if sync:
        for name in UNSYNCABLE_CHANGES:
            list_item.setProperty(name, 'false')


_ROUTES = {
    '': Router._list_root,
    'continue': Router._list_continue_watching,
    'movies': Router._list_catalogue,
    'movies/all': Router._list_catalogue_titles,
    'movies/genre': Router._list_catalogue_titles,
    'shows': Router._list_catalogue,
    'shows/all': Router._list_catalogue_titles,
    'shows/genre': Router._list_catalogue_titles,
    'search': Router._list_search,
    'search/new': Router._new_search,
    'search/recent': Router._list_recent_searches,
    'search/results': Router._list_search_results,
    'search/forget': Router._forget_search,
    'show': Router._list_show,
    'season': Router._list_season,
    'play': Router._play,
    'signin': Router._sign_in,
    'signout': Router._sign_out,
}
