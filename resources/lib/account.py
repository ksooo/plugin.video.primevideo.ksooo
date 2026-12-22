# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""The signed-in Amazon account: signing in and out, and the access token.

Signing in registers Kodi as a device of the account, the way a TV does: the
user enters a code shown by the add-on on Amazon's website. The add-on then
acts as Prime Video's Android TV app. The tokens are kept in the profile
directory, not in the settings.
"""

import time
import uuid
from urllib.parse import urlencode

import xbmc
import xbmcgui

from . import addon
from . import http

ACCOUNT_FILE = 'account.json'

AUTH_URL = 'https://api.amazon.com/auth/'
CODE_URL = 'https://www.primevideo.com/mytv'
STARTUP_URL = 'https://atv-ps.amazon.com/cdp/usage/v3/GetAppStartupConfig'

DEVICE_TYPE = 'A43PXU4ZN2AL1'
APP_NAME = 'com.amazon.avod.thirdpartyclient'
APP_VERSION = '130050002'

#: An access token this close to its expiry is renewed before use.
EXPIRY_MARGIN_SECONDS = 60

DEVICE_NAME = 'Kodi'
MAX_DEVICE_NUMBER = 20

#: How often the sign-in dialogue asks Amazon whether the code was entered,
#: unless Amazon says otherwise.
POLL_SECONDS = 5
CANCEL_CHECK_SECONDS = 0.5


class Account:
    """What the add-on keeps of the signed-in account."""

    def __init__(self, data):
        self.serial = data['serial']
        self.atv_url = data['atv_url']
        self.marketplace = data['marketplace']
        self._data = data

    def access_token(self):
        """Return a valid access token, renewed if needed; None if Amazon refuses that."""
        if self._data['expires_at'] - EXPIRY_MARGIN_SECONDS > time.time():
            return self._data['access_token']
        response = http.request_json(AUTH_URL + 'token', payload={
            'app_name': APP_NAME, 'app_version': APP_VERSION,
            'source_token_type': 'refresh_token', 'source_token': self._data['refresh_token'],
            'requested_token_type': 'access_token'})
        if 'access_token' not in response:
            addon.log_error('renewing the access token failed: {}'.format(response))
            return None
        self._data['access_token'] = response['access_token']
        self._data['expires_at'] = time.time() + int(response['expires_in'])
        addon.save_json(addon.profile_path(ACCOUNT_FILE), self._data)
        return self._data['access_token']


def load():
    """Return the signed-in account, None if nobody is signed in."""
    data = addon.load_json(addon.profile_path(ACCOUNT_FILE), None)
    return Account(data) if data else None


def sign_in():
    """Register Kodi as a device of the account the user enters the code for.

    Returns whether that succeeded.
    """
    serial = uuid.uuid4().hex
    device = _device_data(serial)
    try:
        code_pair = http.request_json(AUTH_URL + 'create/codepair', payload={'code_data': device})
        if 'public_code' not in code_pair:
            raise http.RequestError('no code: {}'.format(code_pair))
        tokens = _wait_for_code(device, code_pair)
        if tokens is None:
            addon.log('sign-in cancelled')
            return False
        data = dict(_territory(serial, tokens['access_token']), serial=serial,
                    access_token=tokens['access_token'], refresh_token=tokens['refresh_token'],
                    expires_at=time.time() + int(tokens['expires_in']))
    except http.RequestError as error:
        addon.log_error('sign-in failed: {}'.format(error))
        addon.notify(addon.localize(30122))
        return False

    addon.save_json(addon.profile_path(ACCOUNT_FILE), data)
    addon.set_bool_setting(addon.SETTING_SIGNED_IN, True)
    addon.notify(addon.localize(30120))
    return True


def sign_out():
    """Remove Kodi from the account's devices and forget the account."""
    signed_in = load()
    deregistered = signed_in is None or _deregister(signed_in)
    # Even if Amazon keeps the device, the user wants the add-on signed out.
    addon.save_json(addon.profile_path(ACCOUNT_FILE), None)
    addon.set_bool_setting(addon.SETTING_SIGNED_IN, False)
    addon.notify(addon.localize(30121 if deregistered else 30127))


def _deregister(signed_in):
    """Remove Kodi from the account's devices; return whether Amazon did."""
    try:
        token = signed_in.access_token()
        if token is None:
            return False
        response = http.request_json(AUTH_URL + 'deregister',
                                     headers={'Authorization': 'Bearer ' + token},
                                     payload={'deregister_all_existing_accounts': False})
    except http.RequestError as error:
        addon.log_error('deregistering failed: {}'.format(error))
        return False
    if 'success' not in response.get('response', {}):
        addon.log_error('deregistering refused: {}'.format(response))
        return False
    return True


def _device_data(serial):
    return {'domain': 'Device', 'device_type': DEVICE_TYPE, 'device_serial': serial,
            'app_name': APP_NAME, 'app_version': APP_VERSION, 'software_version': APP_VERSION,
            'device_model': 'SHIELD Android TV', 'os_version': '30', 'device_name': DEVICE_NAME}


def _wait_for_code(device, code_pair):
    """Show the code until the user entered it; return the tokens, None if cancelled."""
    dialog = xbmcgui.DialogProgress()
    dialog.create(addon.localize(30016),
                  addon.localize(30111).format(CODE_URL, code_pair['public_code']))
    monitor = xbmc.Monitor()
    request = {'auth_data': {'code_pair': {'public_code': code_pair['public_code'],
                                           'private_code': code_pair['private_code']}},
               'registration_data': device,
               'requested_token_type': ['bearer', 'website_cookies'],
               'requested_extensions': ['device_info', 'customer_info'],
               'cookies': {'domain': '.amazon.com', 'website_cookies': []}}
    deadline = time.monotonic() + int(code_pair.get('expires_in', 600))
    poll_seconds = int(code_pair.get('polling_interval_in_seconds', POLL_SECONDS))
    try:
        while time.monotonic() < deadline:
            wait_until = time.monotonic() + poll_seconds
            while time.monotonic() < wait_until:
                if dialog.iscanceled() or monitor.waitForAbort(CANCEL_CHECK_SECONDS):
                    return None
            tokens = _register(request)
            if tokens is not None:
                return tokens
        raise http.RequestError('the code expired')
    finally:
        dialog.close()


def _register(request):
    """Return the tokens once the code was entered, None before.

    Amazon refuses a name another device of the account has, so further
    devices get numbered names such as 'Kodi 2'.
    """
    for number in range(1, MAX_DEVICE_NUMBER + 1):
        request['registration_data']['device_name'] = DEVICE_NAME if number == 1 else '{} {}'.format(
            DEVICE_NAME, number)
        response = http.request_json(AUTH_URL + 'register', payload=request).get('response', {})
        if 'success' in response:
            return response['success']['tokens']['bearer']
        error = response.get('error', {}).get('code')
        if error == 'Unauthorized':
            return None
        if error != 'DuplicateDeviceName':
            raise http.RequestError('registration refused: {}'.format(error))
    raise http.RequestError('no free device name')


def _territory(serial, access_token):
    """Return where the account's Prime Video lives."""
    query = urlencode({'deviceTypeID': DEVICE_TYPE, 'deviceID': serial, 'firmware': '1',
                       'version': '1', 'format': 'json'})
    config = http.request_json('{}?{}'.format(STARTUP_URL, query),
                               headers={'Authorization': 'Bearer ' + access_token})
    try:
        website = config['territoryConfig']['defaultVideoWebsite']
        region = config['customerConfig']['homeRegion'].lower()
        marketplace = config['territoryConfig']['avMarketplace']
    except KeyError as error:
        raise http.RequestError('no territory: {}'.format(config)) from error
    # The API host of a region outside North America carries the region, e.g. atv-ps-eu.
    host_prefix = 'atv-ps' if region == 'na' else 'atv-ps-' + region
    return {'atv_url': website.replace('//www.', '//{}.'.format(host_prefix)),
            'marketplace': marketplace}
