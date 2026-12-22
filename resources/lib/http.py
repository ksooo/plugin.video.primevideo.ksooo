# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""HTTP requests, built on the standard library."""

import gzip
import json
from urllib.error import HTTPError
from urllib.error import URLError
from urllib.request import Request
from urllib.request import urlopen

TIMEOUT_SECONDS = 15

#: Amazon's services serve the app of an Android TV device.
USER_AGENT = 'Dalvik/2.1.0 (Linux; U; Android 11; SHIELD Android TV RQ1A.210105.003)'


class RequestError(Exception):
    """A request failed: no connection, a timeout, an error status or no JSON."""


def request_json(url, headers=None, payload=None, data=None):
    """Send a request and return the decoded JSON response.

    payload is sent as JSON, data as it is; with neither the request is a GET.
    An error status with a JSON body is returned as well: Amazon reports its
    errors that way.
    """
    headers = _headers(headers, 'application/json')
    if payload is not None:
        data = json.dumps(payload).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    elif isinstance(data, str):
        data = data.encode('utf-8')
    request = Request(url, data=data, headers=headers, method='POST' if data is not None else 'GET')
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return _decode(response.read(), response.headers)
    except HTTPError as error:
        try:
            return _decode(error.read(), error.headers)
        except ValueError:
            raise RequestError('HTTP {} from {}'.format(error.code, url)) from error
    except (URLError, OSError, ValueError) as error:
        raise RequestError('{} from {}'.format(error, url)) from error


def request_text(url):
    """Send a GET request and return the text of the response."""
    request = Request(url, headers=_headers(None, '*/*'))
    try:
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return _body(response.read(), response.headers).decode('utf-8')
    except (URLError, OSError, ValueError) as error:
        raise RequestError('{} from {}'.format(error, url)) from error


def _headers(headers, accept):
    return dict(headers or {}, **{'User-Agent': USER_AGENT, 'Accept': accept,
                                  'Accept-Encoding': 'gzip'})


def _body(body, headers):
    if headers.get('Content-Encoding') == 'gzip':
        return gzip.decompress(body)
    return body


def _decode(body, headers):
    body = _body(body, headers)
    return json.loads(body.decode('utf-8')) if body else {}
