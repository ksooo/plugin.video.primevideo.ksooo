# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""A simulated Kodi and Amazon for the tests: xbmc* stubs, Amazon's answers and a base case.

Importing this module installs the stubs, so it has to come before any import
of resources.lib.
"""

import copy
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from unittest import mock
from urllib.parse import parse_qsl
from urllib.parse import urlsplit

LOG = []
NOTIFICATIONS = []
BUILTINS = []
CONFIRMATIONS = []
CONFIRM_ANSWER = [True]
INPUT_ANSWER = ['']
PLUGIN_ITEMS = []
PLUGIN_STATE = {}
INFO_LABELS = {}
LANGUAGE = ['de']
SETTINGS = {}
#: Progress dialogue events, and whether the user pressed cancel.
PROGRESS = []
PROGRESS_CANCELED = [False]
#: The device's Widevine security level as Kodi's CryptoSession reports it.
WIDEVINE_LEVEL = ['']
#: Seconds passed; every waitForAbort() lets its timeout pass.
CLOCK = [0.0]
#: What Kodi plays, (file, position) or None for nothing, one entry per waitForAbort().
PLAYBACK = []
#: Seek requests to the player, in seconds.
SEEKS = []
#: The windows of add-on windows shown and not closed yet.
WINDOWS = []
#: Kodi's active window and dialogue.
WINDOW_IDS = {'window': 12005, 'dialog': 9999}
#: The integer settings of the add-on.
INT_SETTINGS = {}
#: The strings the tests read placeholders from; all others are 'L<id>'.
STRINGS = {30111: 'Enter {1} at {0}', 30202: 'Season {0}'}

TEST_DIR = os.path.join(tempfile.gettempdir(), 'plugin.video.primevideo.ksooo-test')


def _make_module(name):
    module = types.ModuleType(name)
    sys.modules[name] = module
    return module


# -- xbmc ---------------------------------------------------------------------

xbmc = _make_module('xbmc')
xbmc.LOGDEBUG, xbmc.LOGINFO, xbmc.LOGWARNING, xbmc.LOGERROR = 0, 1, 2, 3
xbmc.log = lambda message, level=0: LOG.append((level, message))
xbmc.executebuiltin = lambda command: BUILTINS.append(command)
xbmc.sleep = lambda milliseconds: None
xbmc.ISO_639_1 = 0
xbmc.getLanguage = lambda format=0, region=False: LANGUAGE[0]
xbmc.getInfoLabel = lambda label: INFO_LABELS.get(label, '')


class Monitor:
    def abortRequested(self):
        return False

    def waitForAbort(self, timeout=None):
        CLOCK[0] += timeout or 0
        if PLAYBACK:
            PLAYBACK.pop(0)
        return False


def _playing():
    if not PLAYBACK or PLAYBACK[0] is None:
        raise RuntimeError('Kodi is not playing any file')
    return PLAYBACK[0]


class Player:
    def isPlaying(self):
        return bool(PLAYBACK) and PLAYBACK[0] is not None

    def getPlayingFile(self):
        return _playing()[0]

    def getTime(self):
        return _playing()[1]

    def seekTime(self, seconds):
        SEEKS.append(seconds)


xbmc.Monitor = Monitor
xbmc.Player = Player

# -- xbmcaddon ----------------------------------------------------------------

xbmcaddon = _make_module('xbmcaddon')

ADDON_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class Settings:
    def setBool(self, setting_id, value):
        SETTINGS[setting_id] = value

    def getBool(self, setting_id):
        return SETTINGS.get(setting_id, False)

    def getInt(self, setting_id):
        return INT_SETTINGS.get(setting_id, 0)


class Addon:
    _INFO = {'id': 'plugin.video.primevideo.ksooo',
             'name': 'Prime Video',
             'icon': 'icon.png',
             'path': ADDON_DIR,
             'profile': 'special://profile/addon_data/plugin.video.primevideo.ksooo/'}

    def getAddonInfo(self, key):
        return self._INFO[key]

    def getLocalizedString(self, string_id):
        return STRINGS.get(string_id, 'L{}'.format(string_id))

    def getSettings(self):
        return Settings()


xbmcaddon.Addon = Addon

# -- xbmcdrm ------------------------------------------------------------------

xbmcdrm = _make_module('xbmcdrm')


class CryptoSession:
    def __init__(self, uuid, cipher, mac):
        pass

    def GetPropertyString(self, name):
        return WIDEVINE_LEVEL[0] if name == 'securityLevel' else ''


xbmcdrm.CryptoSession = CryptoSession

# -- xbmcvfs ------------------------------------------------------------------

xbmcvfs = _make_module('xbmcvfs')
xbmcvfs.translatePath = lambda path: os.path.join(TEST_DIR, path.replace('special://', ''))

# -- xbmcgui ------------------------------------------------------------------

xbmcgui = _make_module('xbmcgui')


class InfoTagVideo:
    """Records every setter call as values[<name without 'set'>]."""

    def __init__(self):
        self.values = {}

    def __getattr__(self, name):
        if not name.startswith('set'):
            raise AttributeError(name)

        def setter(*args):
            self.values[name[3:]] = args[0] if len(args) == 1 else args
        return setter


class ListItem:
    def __init__(self, label='', label2='', path='', offscreen=False):
        self.label = label
        self.path = path
        self.mime_type = None
        self.content_lookup = True
        self.properties = {}
        self.is_folder = None
        self.art = {}
        self.info_tag = InfoTagVideo()
        self.context_menu = []

    def addContextMenuItems(self, items, replaceItems=False):
        self.context_menu.extend(items)

    def setIsFolder(self, is_folder):
        self.is_folder = is_folder

    def setArt(self, art):
        self.art.update(art)

    def getVideoInfoTag(self):
        return self.info_tag

    def setMimeType(self, mime_type):
        self.mime_type = mime_type

    def setContentLookup(self, enable):
        self.content_lookup = enable

    def setProperty(self, key, value):
        self.properties[key] = value


class Dialog:
    def notification(self, heading, message, icon=None, time=5000, sound=True):
        NOTIFICATIONS.append(message)

    def yesno(self, heading, message, *args, **kwargs):
        CONFIRMATIONS.append(message)
        return CONFIRM_ANSWER[0]

    def input(self, heading, defaultt='', type=0, option=0, autoclose=0):
        return INPUT_ANSWER[0]


class DialogProgress:
    def create(self, heading, message=''):
        PROGRESS.append(('create', heading, message))

    def iscanceled(self):
        return PROGRESS_CANCELED[0]

    def close(self):
        PROGRESS.append(('close',))


class Action:
    def __init__(self, action_id):
        self._id = action_id

    def getId(self):
        return self._id


class ControlButton:
    _next_id = [3000]

    def __init__(self, x, y, width, height, label, **kwargs):
        self.label = label
        self.textures = (kwargs.get('focusTexture'), kwargs.get('noFocusTexture'))
        self.visible = True
        self._id = ControlButton._next_id[0]
        ControlButton._next_id[0] += 1

    def setVisible(self, visible):
        self.visible = visible

    def getId(self):
        return self._id


class WindowDialog:
    """An add-on window; press() and act() call back as Kodi would."""

    def __init__(self):
        self.controls = []
        self.focused = None

    def addControl(self, control):
        self.controls.append(control)

    def setFocus(self, control):
        self.focused = control

    def show(self):
        WINDOWS.append(self)

    def close(self):
        # Whether a control was left visible while its window closed.
        self.closed_visible = any(control.visible for control in self.controls)
        if self in WINDOWS:
            WINDOWS.remove(self)

    def press(self):
        self.onControl(self.focused)
        self.onAction(Action(ACTION_SELECT_ITEM))

    def act(self, action_id):
        self.onAction(Action(action_id))


ACTION_MOVE_LEFT, ACTION_MOVE_RIGHT, ACTION_MOVE_UP, ACTION_MOVE_DOWN = 1, 2, 3, 4
ACTION_SELECT_ITEM = 7
ACTION_PREVIOUS_MENU = 10
ACTION_PAUSE = 12
ACTION_NAV_BACK = 92
ACTION_MOUSE_MOVE = 107
ACTION_CONTEXT_MENU = 117
for _name, _value in list(globals().items()):
    if _name.startswith('ACTION_'):
        setattr(xbmcgui, _name, _value)

xbmcgui.Action = Action
xbmcgui.ControlButton = ControlButton
xbmcgui.WindowDialog = WindowDialog
xbmcgui.getCurrentWindowId = lambda: WINDOW_IDS['window']
xbmcgui.getCurrentWindowDialogId = lambda: WINDOW_IDS['dialog']
xbmcgui.ListItem = ListItem
xbmcgui.Dialog = Dialog
xbmcgui.DialogProgress = DialogProgress

# -- xbmcplugin ---------------------------------------------------------------

xbmcplugin = _make_module('xbmcplugin')


def _add_directory_items(handle, items, total=0):
    PLUGIN_ITEMS.extend(items)
    return True


def _end_of_directory(handle, succeeded=True, updateListing=False, cacheToDisc=True):
    PLUGIN_STATE['succeeded'] = succeeded
    PLUGIN_STATE['cacheToDisc'] = cacheToDisc


def _set_resolved_url(handle, succeeded, listitem):
    PLUGIN_STATE['resolved'] = succeeded
    PLUGIN_STATE['resolved_item'] = listitem


def _add_sort_method(handle, sortMethod, labelMask='', label2Mask=''):
    PLUGIN_STATE.setdefault('sort_methods', []).append(sortMethod)
    PLUGIN_STATE.setdefault('label_masks', []).append(labelMask)


xbmcplugin.SORT_METHOD_UNSORTED = 'unsorted'
xbmcplugin.SORT_METHOD_LABEL = 'label'
xbmcplugin.SORT_METHOD_TITLE = 'title'
xbmcplugin.SORT_METHOD_EPISODE = 'episode'
xbmcplugin.addDirectoryItems = _add_directory_items
xbmcplugin.endOfDirectory = _end_of_directory
xbmcplugin.setResolvedUrl = _set_resolved_url
xbmcplugin.addSortMethod = _add_sort_method
xbmcplugin.setPluginCategory = lambda handle, category: PLUGIN_STATE.__setitem__('category',
                                                                                category)
xbmcplugin.setContent = lambda handle, content: PLUGIN_STATE.__setitem__('content', content)


def reset_output():
    del LOG[:], NOTIFICATIONS[:], PLUGIN_ITEMS[:], BUILTINS[:], CONFIRMATIONS[:], PROGRESS[:]
    PLUGIN_STATE.clear()


def reset():
    reset_output()
    INFO_LABELS.clear()
    INFO_LABELS['System.Locale(iso)'] = 'DE'
    LANGUAGE[0] = 'de'
    CONFIRM_ANSWER[0] = True
    INPUT_ANSWER[0] = ''
    SETTINGS.clear()
    PROGRESS_CANCELED[0] = False
    WIDEVINE_LEVEL[0] = ''
    CLOCK[0] = 0.0
    del PLAYBACK[:]
    del SEEKS[:], WINDOWS[:]
    WINDOW_IDS.update(window=12005, dialog=9999)
    INT_SETTINGS.clear()
    shutil.rmtree(TEST_DIR, ignore_errors=True)


# The add-on modules must not be imported before the stubs above are in place.
sys.path.insert(0, ADDON_DIR)

from resources.lib import account  # noqa: E402
from resources.lib import addon  # noqa: E402
from resources.lib import api  # noqa: E402
from resources.lib import http  # noqa: E402
from resources.lib.router import Router  # noqa: E402

BASE_URL = 'plugin://plugin.video.primevideo.ksooo/'
ATV_URL = 'https://atv-ps-eu.amazon.de'


# -- Amazon -------------------------------------------------------------------

class Request:
    """A request the add-on sent: the URL without query, the query, headers and payload."""

    def __init__(self, url, headers, payload, data):
        parts = urlsplit(url)
        self.url = '{}://{}{}'.format(parts.scheme, parts.netloc, parts.path)
        self.query = dict(parse_qsl(parts.query, keep_blank_values=True))
        self.headers = dict(headers or {})
        # The add-on may change a payload after sending it.
        self.payload = copy.deepcopy(payload)
        self.data = data


class FakeAmazon:
    """Answers the add-on's requests the way Amazon does.

    pages maps the transform of a page to its resource, or to a function that
    returns the resource for the query; a missing page, or None, is answered
    with an error.
    """

    def __init__(self):
        self.requests = []
        self.code_pair = {'public_code': 'ABC123', 'private_code': 'private',
                          'expires_in': 600, 'polling_interval_in_seconds': 3}
        #: The answers to registering in turn, see registered() and refused().
        self.registrations = [registered()]
        self.renewal = {'access_token': 'access-2', 'expires_in': 3600}
        #: The answer to deregistering, or the RequestError it fails with.
        self.deregistration = {'response': {'success': {}}}
        self.home_region = 'EU'
        self.pages = {}
        self.playback = playback_response()
        #: The manifests by URL.
        self.manifests = {'https://cdn2.example/title/manifest.mpd': MANIFEST}
        self.progress = progress_response()

    def request_json(self, url, headers=None, payload=None, data=None):
        request = Request(url, headers, payload, data)
        self.requests.append(request)
        if request.url == account.AUTH_URL + 'create/codepair':
            return self.code_pair
        if request.url == account.AUTH_URL + 'register':
            return self.registrations.pop(0)
        if request.url == account.AUTH_URL + 'token':
            return self.renewal
        if request.url == account.AUTH_URL + 'deregister':
            if isinstance(self.deregistration, Exception):
                raise self.deregistration
            return self.deregistration
        if request.url == account.STARTUP_URL:
            return {'territoryConfig': {'defaultVideoWebsite': 'https://www.amazon.de',
                                        'avMarketplace': 'A1PA6795UKMFR9'},
                    'customerConfig': {'homeRegion': self.home_region}}
        if request.url == ATV_URL + api.PLAYBACK_PATH:
            return self.playback
        if request.url == ATV_URL + api.PROGRESS_PATH:
            return self.progress
        for path in (api.PAGE_PATH, api.LANDING_PATH):
            if request.url.startswith(ATV_URL + path):
                page = self.pages.get(request.url[len(ATV_URL + path):])
                if callable(page):
                    page = page(request.query)
                if page is None:
                    return {'metadata': {'message': 'MissingRequiredParameterException'}}
                return {'resource': page}
        raise AssertionError('unexpected request: {}'.format(url))

    def request_text(self, url):
        self.requests.append(Request(url, None, None, None))
        if url not in self.manifests:
            raise http.RequestError('HTTP 404 from {}'.format(url))
        return self.manifests[url]

    def sent(self, url):
        return [request for request in self.requests if request.url == url]

    def pages_sent(self, transform, path=api.PAGE_PATH):
        return self.sent(ATV_URL + path + transform)

    def reports(self):
        """The progress reports sent, as (title, event, timecode)."""
        return [(request.query['asin'], request.query['event'], request.query['timecode'])
                for request in self.sent(ATV_URL + api.PROGRESS_PATH)]


def registered(access_token='access-1'):
    """Amazon's answer to registering once the user entered the code."""
    return {'response': {'success': {'tokens': {'bearer': {
        'access_token': access_token, 'refresh_token': 'refresh-1', 'expires_in': '3600'}}}}}


def refused(code):
    """Amazon's answer to registering when it refuses, e.g. 'Unauthorized' before the code."""
    return {'response': {'error': {'code': code}}}


MANIFEST = ('<MPD type="static"><Period duration="PT2H"><AdaptationSet contentType="video">'
            '<Representation id="1"><BaseURL>video_1.mp4</BaseURL></Representation>'
            '</AdaptationSet></Period></MPD>')


def playback_response():
    return {'playbackUrls': {
        'defaultUrlSetId': '2',
        'urlSets': {'1': {'urls': {'manifest': {'url': 'https://cdn1.example/title/manifest.mpd'}}},
                    '2': {'urls': {'manifest': {'url': 'https://cdn2.example/title/manifest.mpd'}}}}},
        'subtitleUrls': [subtitle('de-de', 'Deutsch'),
                         subtitle('en-us', 'English [CC]', 'sdh')],
        'forcedNarratives': [subtitle('de-de', 'Deutsch', 'narrative')],
        'transitionTimecodes': {'skipElements': [skip_element('RECAP', 8000, 65000),
                                                 skip_element('INTRO', 618000, 708000)]}}


def skip_element(kind, start_ms, end_ms):
    return {'buttonShowtimeMs': 7000, 'elementType': kind, 'startTimecodeMs': start_ms,
            'endTimecodeMs': end_ms}


def progress_response(interval_seconds=180):
    return {'message': {'statusCode': 'SUCCESS', 'timestamp': 1797950703,
                        'body': {'statusCallbackIntervalSeconds': interval_seconds,
                                 'canStream': True}},
            'signature': 'NotAvailable'}


def subtitle(language, name, subtitle_type='subtitle'):
    """A subtitle as the playback resources list it."""
    return {'displayName': name, 'format': 'TTMLv2', 'languageCode': language,
            'subtype': 'dialog', 'type': subtitle_type,
            'url': 'https://timedtext.example/{}-{}.ttml2'.format(language, subtitle_type)}


def title_model(title_id, name, content_type='MOVIE', in_prime=True, **extra):
    """A title as Amazon's pages list it."""
    model = {'linkAction': {'titleId': title_id, 'type': 'detail'},
             'contentType': content_type,
             'title': name,
             'synopsis': 'About ' + name,
             'showPrimeEmblem': in_prime,
             'titleImageUrls': {'BOX_ART': 'https://images.example/{}.jpg'.format(title_id)},
             'heroImageUrl': 'https://images.example/{}-hero.jpg'.format(title_id)}
    model.update(extra)
    return model


def titles_page(*models):
    return {'titles': [{'collectionItemList': [{'model': model} for model in models]}]}


def sign_in(expires_in=3600):
    """Sign in by putting the account file in place."""
    addon.save_json(addon.profile_path(account.ACCOUNT_FILE), {
        'serial': 'serial-1', 'atv_url': ATV_URL, 'marketplace': 'A1PA6795UKMFR9',
        'access_token': 'access-1', 'refresh_token': 'refresh-1',
        'expires_at': time.time() + expires_in})


def stored_account():
    return addon.load_json(addon.profile_path(account.ACCOUNT_FILE), None)


class AddonTestCase(unittest.TestCase):
    """Gives every test clean stubs, an empty profile and a fake Amazon."""

    def setUp(self):
        reset()
        addon.widevine_security_level.cache_clear()
        self.amazon = FakeAmazon()
        for patcher in (mock.patch.object(http, 'request_json', self.amazon.request_json),
                        mock.patch.object(http, 'request_text', self.amazon.request_text)):
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        shutil.rmtree(TEST_DIR, ignore_errors=True)

    def dispatch(self, route='', query=''):
        """Run the plugin for the given route and query and return its items."""
        reset_output()
        Router([BASE_URL + route, '1', query]).dispatch()
        return list(PLUGIN_ITEMS)

    @staticmethod
    def errors():
        return [message for level, message in LOG if level == xbmc.LOGERROR]

    @staticmethod
    def labels(items):
        return [list_item.label for url, list_item, is_folder in items]
