# Maintaining the add-on

## Routes

Every listing and every action has a path of its own below the add-on root,
dispatched by `router.py`, ending with a slash as in `play/?id=<id>`. Kodi
stores resume points and play counts of plugin items under their URL, and
looks up the path part with a trailing slash; without it, listings never show
them. Changing the URL of a title loses what Kodi keeps of it.

## Prime Video's app API - expect breakage here

`api.py` poses as Prime Video's Android TV app (device type `A43PXU4ZN2AL1`),
on the API host of the account's region, e.g. `atv-ps-eu.amazon.de`, which
signing in finds with `GetAppStartupConfig`. None of it is documented or
promised. Pages come from two transforms:

* `getDataByTransform`: the search (`searchInitial`, `searchNext`) and the
  details of a show or season (`atf/v3`).
* `getDataByJvmTransform`: the home page (`landing`), for the continue
  watching row.

Should Amazon change the layout of a response, the folder turns up empty or
fails with a notification; the log names the request.

## Listings

### Movies and shows

Amazon's browse pages list every season of a show on its own. A search lists
whole shows, so `Client.catalogue()` searches for every title (`*`) and
applies the search's filters "included in Prime" and "movies" or "shows",
then offers the genre filters of the result. A filter's `serviceToken`
(base64) holds the catalogue query, which is how the filters are told apart,
e.g. `p_n_ways_to_watch=7448695031` for Prime. Choosing a filter that is
applied already lifts it again. Finding the filters takes several requests,
so `router.py` keeps them for an hour in Kodi's temp directory, per kind and
locale.

A genre lists at most 120 titles, sorted by title: the search's own order
means nothing for `*`. Titles of Amazon's channels and those to rent or buy
are left out (`showPrimeEmblem`).

### Shows, seasons and episodes

The details of a season list its episodes and the show's other seasons;
those of a show are those of its latest season. A show with a single season
lists its episodes right away. Episode 0 is the season's trailer, and an
episode without `playbackActions` is not in Prime; both are left out. The
label mask puts the episode number in front, e.g. "6x02 Azure Dragon".

Amazon's catalogue has its errors, such as an episode listed twice. The
add-on shows what Amazon delivers.

### Continue watching

The row with the tag `watchNextCarousel` of the home page, looked for on the
first page and up to three more. Its cards carry the title to play and the
position, but little else; the details page of each card's title is fetched
in parallel for plot, art and, for an episode, its show and number.

### Search

As in plugin.video.yt: "New search..." is an action that sends Kodi to the
results with `Container.Update`, so they have a URL of their own. The 20
recent searches live in the profile directory.

## Signing in

`account.py` runs Amazon's code-pair flow (`auth/create/codepair`,
`auth/register`) and registers Kodi as a device of the account, named "Kodi",
or "Kodi 2" and so on when Amazon answers `DuplicateDeviceName`. The tokens
live in `account.json` in the profile directory, never in the settings; the
hidden setting `signed_in` only mirrors it for the settings dialogue.
Signing out deregisters the device (`auth/deregister`) and forgets the
account even when Amazon refuses.

## Playback

### Quality

Amazon grants HD and UHD licenses to Widevine L1 only. The quality asked for
in `GetPlaybackResources` therefore depends only on the security level of
the device's Widevine, not on the platform: UHD with the HDR formats the
display supports for L1, SD otherwise. Amazon still decides per title; some
come in HD only.

### Licenses

Every manifest has two keys, one for the video and one shared by all audio
tracks (`DUAL_KEY`), so ISA requests two licenses. The challenge goes as
`widevine2Challenge` in a form body; the license comes back as base64 in
the JSON path `widevine2License/license`.

### The manifest

`manifest.py` changes Amazon's manifest as text - it is some 20 MB:

* A `BaseURL` for the segments, since ISA loads the manifest from elsewhere.
* Every audio track but the plain dialogue one (`audioTrackId` ending in
  `_dialog_<n>`) is `default="false"`, audio description `impaired`. Amazon
  marks all of them as main.
* Subtitles and forced narratives come apart from the manifest as TTML. Each
  becomes a text AdaptationSet with the file's URL on its Representation.
  A manifest with several periods gets none: the subtitles are timed for the
  whole title.

`manifestserver.py` serves the result once on `127.0.0.1`, as in
plugin.video.yt, from the plugin call itself.

### Progress

All of it depends on the setting `sync`, off by default: off, nothing is
reported, listings carry no position or watched state from Amazon, and the
root menu leaves out continue watching, which only Amazon fills.

The plugin call stays alive while Kodi plays the title (`progress.py`) and
reports `START`, `PLAY` and `STOP` with the position to `UpdateStream`, in
the interval Amazon asks for. Reporting position 0 puts a title into
continue watching; reporting its runtime marks it watched and removes it.
Changes made in Kodi's context menu are not passed on: marking watched
would work this way, marking unwatched and resetting a resume point would
not, so none of them is. With `sync` on, every playable item sets the item
properties `SupportsMarkWatched`, `SupportsMarkUnwatched` and
`SupportsResetResumePoint` to `false` (`UNSYNCABLE_CHANGES`), with which
Kodi 23 hides those entries; older versions ignore them.

### Skipping intros and recaps

`GetPlaybackResources` delivers the parts to skip with `TransitionTimecodes`
(`skipElements`, `RECAP` and `INTRO`). `skip.py` shows its button as a
`WindowDialog` while such a part plays, over full screen video with no
dialogue open but Kodi's info at the start (10142), which lets every key
through.

The window is modal: Kodi drops the actions it does not handle, while player
actions such as Pause reach Kodi anyway. So the navigation keys are passed on
with `Action()` as Kodi's default keymap maps them in full screen video
(`FORWARDED_ACTIONS`), and hide the button. `ChapterOrBigStepForward` and
`ChapterOrBigStepBack` exist from Kodi 22 on.

Over video on a surface of its own, as on Android, Kodi redraws the interface
only where something changed, and closing a window marks nothing. The button
is therefore hidden first and its window closed a moment later; otherwise its
picture stays on screen until something else redraws there.

## Tests

The add-on logic runs without Kodi. `tests/support.py` installs stand-ins for
the `xbmc*` modules:

```sh
python3 -m unittest discover -s tests -t .
```

Plain `unittest`, nothing beyond the standard library. The CI runs the tests
with Python 3.8, as Kodi on Linux uses the system's Python, and 3.14, the one
Kodi 22 ships on Windows, Android and macOS.

Out of reach of the tests: Amazon's real responses, the licenses and
everything ISA does with the manifest.

## Checking a real install

Changes to `.py` files take effect the next time the add-on is opened. Changes
to `addon.xml` and the `strings.po` files need a Kodi restart: a new string
shows empty until then. Entries prefixed with `[plugin.video.primevideo.ksooo]`
in `kodi.log` are this add-on's own; all but errors, the requests included,
only with debug logging on.
