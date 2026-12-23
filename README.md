# Prime Video

A Kodi video add-on for Amazon Prime Video: the titles you are watching, the movies and shows
included in Prime, and search as folders in Kodi's video window.

![icon](resources/icon.png)

## Folders

The top level offers:

* **Continue watching**: the titles the account is in the middle of, as in the row of the same
  name in Amazon's apps - for a show, the episode to go on with, labelled with the show and the
  episode's number, e.g. "The Expanse – 6x02 Azure Dragon". Only offered while playback is
  synced with Amazon, see below.
* **Movies** and **Shows**: **All**, then Amazon's genres, each with up to 120 titles included in
  Prime, sorted by title.
* **Search**: a new search, and the 20 recent searches to run again or delete.

All folders list only titles included in Prime; titles of Amazon's channels and those to rent or
buy are left out. A show leads to its seasons and their episodes, numbered as in
"6x02 Azure Dragon"; a show with a single season lists its episodes right away.

## Playback

Titles play through `inputstream.adaptive`. The quality depends only on the device's Widevine
security level:

* **Widevine L1**, as on an NVIDIA Shield, gets up to UHD and HDR where the title and the display
  have them. Amazon decides per title: some come in HD only, even with an UHD device.
* Any other device, such as a computer, gets SD, since Amazon grants it no license for more.

Kodi's own dialogues switch between:

* **Audio**: every audio track Amazon offers. In each language, the plain dialogue track comes
  first; audio description, commentary and boosted dialogue are there to choose. Which language
  plays follows Kodi's audio language setting.
* **Subtitles**: the subtitles of the title, and the forced narratives which translate signs and
  foreign speech.

Where Amazon marks a recap or an intro, a button **Skip recap** or **Skip intro** shows while it
plays, over the video in full screen. **OK** skips to the end of the part; any other key hides the
button and acts as usual. The setting **Playback ▸ Skip intros and recaps** skips them
automatically instead, or never.

## Syncing with Amazon

With **Playback ▸ Sync playback position with Amazon**, off by default, Kodi and the account
stay in step on how far you got. Off, nothing goes to Amazon and nothing comes from it: Kodi
keeps resume points and watched state on its own, and **Continue watching** is not offered.
Switched on:

* While a title plays in Kodi, the add-on reports the position to Amazon, so Amazon's apps go on
  where Kodi stopped, and the title shows up in **Continue watching**.
* Episodes resume where they were left, wherever they were watched, and count as watched once
  Amazon considers them finished. Movies resume from Amazon's position in **Continue watching**;
  in the other folders, what Kodi remembers holds.

Marking a title watched or unwatched in Kodi or resetting its resume point does not reach Amazon.
While syncing is on, Kodi 23 and newer therefore leave these context menu entries out; older
versions offer them, but Amazon's state comes back with the next listing.

## Requirements

Kodi 22 (Piers) or newer and the add-on `inputstream.adaptive` with Widevine, which plays the
titles. An Amazon account with Prime Video in its country.

## Setup

Open the add-on. Without an account, it shows a code to enter on Amazon's website, on a phone or
computer; once that is done, the folders appear. **Settings ▸ Account ▸ Sign in** does the same.

Signing in registers Kodi as a device of the Amazon account, named "Kodi", or "Kodi 2" and so on
where the account has a device of that name already. It shows up among the account's devices on
Amazon's website, where it can be removed as well.

**Settings ▸ Account ▸ Sign out** removes Kodi from the account's devices and makes the add-on
forget the account.

## Trademark

Prime Video and its logo are trademarks of Amazon.com, Inc. or its affiliates. The logo used as the
add-on icon belongs to its owner and is not covered by the GPL license of this add-on. This add-on
is not affiliated with, endorsed or sponsored by Amazon.
