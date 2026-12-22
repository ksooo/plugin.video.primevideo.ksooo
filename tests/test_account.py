# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Tests for resources.lib.account, driven through the settings routes."""

import time
import types
from unittest import mock

# Importing support installs the xbmc* stubs, so it has to come first.
from tests import support
from tests.support import AddonTestCase
from tests.support import refused
from tests.support import registered

from resources.lib import account
from resources.lib import addon
from resources.lib import http


class SignInTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        clock = types.SimpleNamespace(monotonic=lambda: support.CLOCK[0], time=time.time)
        patcher = mock.patch.object(account, 'time', clock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def registrations(self):
        return self.amazon.sent(account.AUTH_URL + 'register')

    def test_the_code_is_shown_with_amazons_address(self):
        self.dispatch('signin')
        self.assertIn('Enter ABC123 at https://www.primevideo.com/mytv', support.PROGRESS[0][2])

    def test_amazon_is_asked_until_the_code_was_entered(self):
        self.amazon.registrations = [refused('Unauthorized'), refused('Unauthorized'), registered()]
        self.dispatch('signin')
        self.assertEqual(len(self.registrations()), 3)
        self.assertEqual(support.PROGRESS[-1], ('close',))
        self.assertEqual(support.NOTIFICATIONS, ['L30120'])

    def test_amazon_is_asked_as_often_as_it_says(self):
        self.amazon.registrations = [refused('Unauthorized'), registered()]
        self.dispatch('signin')
        self.assertEqual(support.CLOCK[0], 6)

    def test_the_account_is_kept_with_its_territory(self):
        self.dispatch('signin')
        stored = support.stored_account()
        self.assertEqual(stored['atv_url'], 'https://atv-ps-eu.amazon.de')
        self.assertEqual(stored['marketplace'], 'A1PA6795UKMFR9')
        self.assertEqual(stored['access_token'], 'access-1')
        self.assertEqual(stored['refresh_token'], 'refresh-1')
        self.assertTrue(support.SETTINGS['signed_in'])

    def test_an_account_in_north_america_uses_the_api_host_without_region(self):
        self.amazon.home_region = 'NA'
        self.dispatch('signin')
        self.assertEqual(support.stored_account()['atv_url'], 'https://atv-ps.amazon.de')

    def test_the_device_registers_with_the_serial_the_code_was_created_for(self):
        self.dispatch('signin')
        code_data = self.amazon.sent(account.AUTH_URL + 'create/codepair')[0].payload['code_data']
        registration = self.registrations()[0].payload
        self.assertEqual(registration['registration_data']['device_serial'],
                         code_data['device_serial'])
        self.assertEqual(registration['auth_data']['code_pair'],
                         {'public_code': 'ABC123', 'private_code': 'private'})
        self.assertEqual(support.stored_account()['serial'], code_data['device_serial'])

    def test_a_device_name_the_account_has_already_is_numbered(self):
        self.amazon.registrations = [refused('DuplicateDeviceName'),
                                     refused('DuplicateDeviceName'), registered()]
        self.dispatch('signin')
        self.assertEqual([request.payload['registration_data']['device_name']
                          for request in self.registrations()], ['Kodi', 'Kodi 2', 'Kodi 3'])
        self.assertEqual(support.NOTIFICATIONS, ['L30120'])

    def test_numbering_starts_over_at_the_next_poll(self):
        self.amazon.registrations = [refused('DuplicateDeviceName'), refused('Unauthorized'),
                                     registered()]
        self.dispatch('signin')
        self.assertEqual([request.payload['registration_data']['device_name']
                          for request in self.registrations()], ['Kodi', 'Kodi 2', 'Kodi'])

    def test_cancelling_leaves_nobody_signed_in(self):
        support.PROGRESS_CANCELED[0] = True
        self.dispatch('signin')
        self.assertEqual(self.registrations(), [])
        self.assertIsNone(support.stored_account())
        self.assertEqual(support.NOTIFICATIONS, [])

    def test_a_refused_registration_fails_the_sign_in(self):
        self.amazon.registrations = [refused('InvalidValue')]
        self.dispatch('signin')
        self.assertIsNone(support.stored_account())
        self.assertEqual(support.NOTIFICATIONS, ['L30122'])
        self.assertEqual(support.PROGRESS[-1], ('close',))

    def test_an_expired_code_fails_the_sign_in(self):
        self.amazon.code_pair['expires_in'] = 7
        self.amazon.registrations = [refused('Unauthorized')] * 3
        self.dispatch('signin')
        self.assertEqual(len(self.registrations()), 3)
        self.assertIsNone(support.stored_account())
        self.assertEqual(support.NOTIFICATIONS, ['L30122'])

    def test_no_code_fails_the_sign_in(self):
        self.amazon.code_pair = {'message': 'InvalidValue'}
        self.dispatch('signin')
        self.assertEqual(support.PROGRESS, [])
        self.assertEqual(support.NOTIFICATIONS, ['L30122'])


class SignOutTest(AddonTestCase):

    def setUp(self):
        super().setUp()
        support.sign_in()
        support.SETTINGS['signed_in'] = True

    def sign_out(self):
        self.dispatch('signout')
        self.assertIsNone(account.load())
        self.assertFalse(support.SETTINGS['signed_in'])

    def test_kodi_is_removed_from_the_devices_and_the_account_forgotten(self):
        self.sign_out()
        deregistration = self.amazon.sent(account.AUTH_URL + 'deregister')[0]
        self.assertEqual(deregistration.headers['Authorization'], 'Bearer access-1')
        self.assertEqual(deregistration.payload, {'deregister_all_existing_accounts': False})
        self.assertEqual(support.NOTIFICATIONS, ['L30121'])

    def test_an_expired_token_is_renewed_for_the_deregistration(self):
        support.sign_in(expires_in=0)
        self.sign_out()
        self.assertEqual(self.amazon.sent(account.AUTH_URL + 'deregister')[0].headers['Authorization'],
                         'Bearer access-2')

    def test_a_refused_deregistration_still_signs_out_and_tells_so(self):
        self.amazon.deregistration = {'response': {'error': {'code': 'InvalidToken'}}}
        self.sign_out()
        self.assertEqual(len(self.errors()), 1)
        self.assertEqual(support.NOTIFICATIONS, ['L30127'])

    def test_a_failed_deregistration_still_signs_out_and_tells_so(self):
        self.amazon.deregistration = http.RequestError('timed out')
        self.sign_out()
        self.assertEqual(len(self.errors()), 1)
        self.assertEqual(support.NOTIFICATIONS, ['L30127'])

    def test_a_refused_token_renewal_still_signs_out_and_tells_so(self):
        support.sign_in(expires_in=0)
        self.amazon.renewal = {'error': 'invalid_grant'}
        self.sign_out()
        self.assertEqual(self.amazon.sent(account.AUTH_URL + 'deregister'), [])
        self.assertEqual(support.NOTIFICATIONS, ['L30127'])

    def test_without_an_account_nothing_is_deregistered(self):
        addon.save_json(addon.profile_path(account.ACCOUNT_FILE), None)
        self.sign_out()
        self.assertEqual(self.amazon.requests, [])
        self.assertEqual(support.NOTIFICATIONS, ['L30121'])


class AccessTokenTest(AddonTestCase):

    def test_a_valid_token_is_used_as_it_is(self):
        support.sign_in()
        self.assertEqual(account.load().access_token(), 'access-1')
        self.assertEqual(self.amazon.requests, [])

    def test_a_token_about_to_expire_is_renewed_and_kept(self):
        support.sign_in(expires_in=30)
        self.assertEqual(account.load().access_token(), 'access-2')
        renewal = self.amazon.sent(account.AUTH_URL + 'token')[0].payload
        self.assertEqual(renewal['source_token'], 'refresh-1')
        stored = support.stored_account()
        self.assertEqual(stored['access_token'], 'access-2')
        self.assertGreater(stored['expires_at'], time.time() + 3000)

    def test_a_refused_renewal_gives_no_token(self):
        support.sign_in(expires_in=0)
        self.amazon.renewal = {'error': 'invalid_grant'}
        self.assertIsNone(account.load().access_token())
        self.assertEqual(len(self.errors()), 1)
        self.assertEqual(support.stored_account()['access_token'], 'access-1')
