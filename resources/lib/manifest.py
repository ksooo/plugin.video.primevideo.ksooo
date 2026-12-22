# -*- coding: utf-8 -*-
#
#  Copyright (C) 2026 ksooo
#  This file is part of plugin.video.primevideo.ksooo
#
#  SPDX-License-Identifier: GPL-2.0-or-later
#  See LICENSE.txt for more information.
#
"""Amazon's DASH manifest made fit for Kodi.

Amazon delivers the subtitles apart from the manifest. Each becomes a text
AdaptationSet holding the whole TTML file, which inputstream.adaptive loads
only once it is chosen. The manifest is changed as text: it is some 20 MB.
"""

import re
from xml.sax.saxutils import escape
from xml.sax.saxutils import quoteattr

from . import addon

_ROLE = '<Role schemeIdUri="urn:mpeg:dash:role:2011" value={}/>'

#: An audio AdaptationSet's start tag; the kind of track is only in its audioTrackId,
#: e.g. de-de_dialog_0, as Amazon marks all of them as main.
_AUDIO_SET = re.compile(r'(<AdaptationSet\b[^>]*\baudioTrackId="[^"]*?_([a-z]+)_\d+"[^>]*)>')
PLAIN_AUDIO = 'dialog'
AUDIO_DESCRIPTION = 'descriptive'


def with_audio_flags(mpd):
    """Return the manifest with every audio track but the plain one off by default.

    Audio description is flagged as such. default and impaired are ISA extensions.
    """
    def flagged(match):
        start_tag, kind = match.groups()
        if kind == PLAIN_AUDIO:
            return match.group(0)
        impaired = ' impaired="true"' if kind == AUDIO_DESCRIPTION else ''
        return '{} default="false"{}>'.format(start_tag, impaired)

    return _AUDIO_SET.sub(flagged, mpd)


def with_subtitles(mpd, manifest_url, subtitles):
    """Return the manifest with the subtitles, served from elsewhere than manifest_url."""
    # The manifest names its segments relative to where it was loaded from.
    base_url = '<BaseURL>{}</BaseURL>'.format(escape(manifest_url.rsplit('/', 1)[0] + '/'))
    mpd = mpd.replace('<Period', base_url + '<Period', 1)
    if mpd.count('</Period>') != 1:
        # Subtitles are timed for the whole title, not for one of several periods.
        addon.log_error('subtitles left out of a manifest with several periods')
        return mpd
    sets = ''.join(_adaptation_set(index, subtitle) for index, subtitle in enumerate(subtitles))
    return mpd.replace('</Period>', sets + '</Period>')


def _adaptation_set(index, subtitle):
    roles = []
    if subtitle.forced:
        roles.append(_ROLE.format(quoteattr('forced-subtitle')))
    if subtitle.impaired:
        roles.append(_ROLE.format(quoteattr('caption')))
    # ISA takes a whole file only from a Representation's BaseURL; name is an ISA extension.
    return ('<AdaptationSet contentType="text" mimeType="application/ttml+xml" lang={} name={}>'
            '{}<Representation id="subtitle-{}"><BaseURL>{}</BaseURL></Representation>'
            '</AdaptationSet>').format(quoteattr(subtitle.language), quoteattr(subtitle.name),
                                       ''.join(roles), index, escape(subtitle.url))
