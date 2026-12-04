# InPost Parcel Tracker

<!-- ha-marketplace:exclude-start -->
[![Release](https://img.shields.io/github/v/release/ha-parcel-integrations/ha-inpost.svg)](https://github.com/ha-parcel-integrations/ha-inpost/releases)
[![Downloads](https://img.shields.io/github/downloads/ha-parcel-integrations/ha-inpost/total.svg)](https://github.com/ha-parcel-integrations/ha-inpost/releases)
[![Marketplace](https://img.shields.io/badge/Marketplace-Default-41BDF5.svg)](https://hacs.xyz)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
<!-- ha-marketplace:exclude-end -->

> 📦 Part of [**ha-parcel-integrations**](https://ha-parcel-integrations.github.io/), a family of package-tracking integrations for Home Assistant that all publish the same parcel format, statuses and events, so they plug into cross-carrier automations and the optional [Parcel Aggregator](https://github.com/ha-parcel-integrations/ha-parcel-aggregator). Browse the other carriers on the website.
>
> 💬 Questions or feedback? Join the discussion on the [Home Assistant community](https://community.home-assistant.io/t/packages-postnl-dhl-nl-dpd-and-gls-parcel-integration/112433/).

> ### ℹ️ New carrier — the detailed status list is still growing
>
> You sign in, your parcels appear as sensors and events, and a locker parcel
> shows as `at_pickup_point`. The auth flow, payload shape and happy path are
> confirmed against a real account; InPost's detailed status string has ~60
> values and only one (`avizo`) has actually been seen on a real parcel
> so far. An unrecognised one still lands in a sensible bucket rather than
> breaking — see [How you can help](#how-you-can-help) if you spot one.

A custom Home Assistant integration that tracks your [InPost](https://inpost.pl) parcels. Choose either your InPost account in Poland or Italy (sign in on InPost's own page, parcels imported automatically) or a public tracking-number hub for Poland, Italy, Portugal, the United Kingdom or Spain.

What makes InPost worth its own integration is the **locker**: a parcel waiting for you reports `at_pickup_point`, and its Paczkomat's name comes along with it — so "notify me when a parcel is ready to collect" is a one-line automation.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Options](#options)
- [Removal](#removal)
- [Sensors](#sensors)
- [Pickup points](#pickup-points)
- [Parcel status reference](#parcel-status-reference)
- [Events](#events)
- [Examples](#examples)
- [Debugging](#debugging)
- [How you can help](#how-you-can-help)
- [Troubleshooting](#troubleshooting)
- [Related integrations](#related-integrations)
- [Disclaimer](#disclaimer)
- [Contributing](#contributing)
- [License](#license)

## Features

- Signs in on InPost's own sign-in page — phone number plus an SMS code, just like the app — and then reads your whole parcel inbox automatically. Nothing to type per parcel.
- Public tracking-number hubs for PL, IT, PT, GB and ES; add codes through **Configure** or `inpost.track_parcel`.
- Per-parcel sensor with the canonical status (`in_transit` / `out_for_delivery` / `at_pickup_point` / `delivered` / …), InPost's own status text, and — for a parcel waiting in a locker — the Paczkomat name.
- Summary sensors: incoming parcels, parcels on their way to a pickup point, parcels awaiting pickup and recently delivered parcels.
- Optional pickup-point sensors: one `binary_sensor` per pickup point, on while a parcel waits inside and off once you collect it — so an automation can trigger on "the parcel is finally in the locker".
- Events + device triggers for no-code automations (parcel registered, status changed, delivered).
- Opt-in per-parcel status history.
- Manual refresh button and a diagnostic last-update sensor.

## Requirements

- An **InPost account in Poland or Italy** (the InPost Mobile app), reachable by SMS on its phone number — for the account path only
- A browser to sign in with once; it does not have to run on the Home Assistant machine

<!-- ha-marketplace:exclude-start -->
## Installation

### Marketplace (recommended)

1. Open the Marketplace and search for **InPost**.
2. Install it and restart Home Assistant if it asks you to.

Or click the button below to open it directly in the Marketplace:

[![Open your Home Assistant instance and open a repository inside the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ha-parcel-integrations&repository=ha-inpost&category=integration)

### Manual

Copy `custom_components/inpost` into your `config/custom_components/` folder and restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Configuration

[![Open your Home Assistant instance and start setting up a new integration.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=inpost)

Or set it up by hand: add the integration via **Settings → Devices & Services → Add Integration → InPost**, then choose one of these paths:

- **Account (auto-import):** choose the country your account is registered in (Poland or Italy), then sign in on InPost's own page and paste back the address it lands on.
- **Tracking codes:** select the delivery market (PL, IT, PT, GB or ES), then add tracking codes through **Configure** or the services below. Create another hub for a different market when needed.

For the account path:

1. Choose the **country** your InPost account is registered in.
2. The next form shows a **sign-in link**. Open it in any browser.
3. Sign in with the **phone number** registered with your InPost account and the SMS code InPost texts you.
4. The page then stops loading on an address starting with `https://account.inpost-group.com/callback?code=`. That is expected. Copy the **whole address** from the address bar and paste it into the form.

That is it — your parcels appear on the next refresh. InPost's sign-in page needs a captcha, which is why the sign-in happens in your browser rather than inside Home Assistant. If the session ever expires, Home Assistant asks you to sign in again the same way; nothing else changes.

You can add more than one account (each is a separate phone number), also one per country. For parcels in Portugal, the United Kingdom or Spain, use a tracking-code hub.

**Italian accounts are new.** Signing in and reading the parcel list are confirmed with a real Italian account, but no Italian parcel has been seen yet, so the parcel details are not confirmed yet. If the log says an Italian parcel "differs from the shape we modelled", please [share a diagnostics file](#how-you-can-help). Italian parcels show their status, sender, pickup point and history; weight and dimensions follow once a real parcel shows their units.

**Already set up with an SMS code before this version?** Nothing changes for you: your setup keeps working as it is. The next time InPost asks you to sign in again, you use the new sign-in page, and your sensors and automations stay as they are.

The public tracking endpoint deliberately does not expose sender/receiver details, locker or pickup-point detail, or an ETA. Its status vocabulary is still being observed, so new public-tracking statuses safely report as `unknown` until confirmed.

## Services

| Service | Fields | Description |
|---|---|---|
| `inpost.track_parcel` | `tracking_code`, `country` (default `PL`), `contents` (optional) | Add a code to that public-tracking hub, optionally noting what is in the parcel. |
| `inpost.untrack_parcel` | `tracking_code`, `country` (default `PL`) | Remove a code from that public-tracking hub. |
| `inpost.update_contents` | `tracking_code`, `contents`, `config_entry_id` (optional) | Set what is in a parcel, tracked or not; an empty `contents` clears it. It goes to every account or hub that lists the code; name one with `config_entry_id` (needed for a code none lists yet). |

The `contents` text you set titles the parcel's calendar event and shows on the next-delivery sensor.

## Options

Open **Configure** on the integration entry:

| Section | Option | Default | Description |
|---|---|---|---|
| Entities | Show parcels as entities | on | One sensor per parcel on the list. Turn it off to keep only the summary sensors (incoming, awaiting pickup, en route to a pickup point). |
| Entities | Show pickup points as entities | off | One binary sensor per pickup point, named after its code. It is on while a parcel waits inside and turns off when you collect it. New pickup points appear on their own; removing or disabling a sensor is manual. |
| Delivered parcels | Filter by / amount | last 7 days | How long delivered parcels stay visible on the delivered sensor. |
| Parcel history | Include status history | off | Adds a `history` attribute per parcel with each status update. |

Polling adapts automatically to parcel state: active delivery is checked more
often, quieter states less often, with no regular checks overnight except the
daily anchors. Public tracking hubs suspend polling when no active parcels
remain and resume immediately after a tracking code is added.

## Removal

Standard HA removal applies: **Settings → Devices & Services → InPost → ⋮ → Delete**.

## Sensors

Entity IDs include the account's phone number, so multiple accounts stay distinct.

| Entity | Description |
|---|---|
| `sensor.inpost_<phone>_incoming_parcels` | Number of active parcels, full list under the `parcels` attribute |
| `sensor.inpost_<phone>_parcel_<number>` | One per parcel; state is the canonical status, attributes carry the full normalised parcel |
| `sensor.inpost_<phone>_next_delivery` | Earliest expected delivery moment across all active parcels |
| `sensor.inpost_<phone>_en_route_to_pickup_point` | Number of active parcels heading for a Paczkomat or pickup point that have not arrived yet, full list under the `parcels` attribute |
| `sensor.inpost_<phone>_awaiting_pickup` | Number of parcels currently waiting to be collected (`at_pickup_point`), full list under the `parcels` attribute — on a tracking hub, the Paczkomat name is not part of that attribute, only the status |
| `sensor.inpost_<phone>_delivered_parcels` | Recently collected parcels (see the retention option) |
| `calendar.inpost_<phone>_deliveries` | Read-only calendar of expected deliveries, no extra API calls |
| `sensor.inpost_<phone>_last_successful_update` | Diagnostic: when InPost was last polled successfully |

A collected parcel moves from its per-parcel sensor to the delivered sensor automatically.

A **Deliveries** calendar entity and a **Refresh** button entity are also
created per account; the button forces an immediate poll without waiting for
the next scheduled interval.

> **Note on the deliveries calendar and "next delivery" sensor:** InPost does
> not publish a delivery time window, so these stay empty. They are kept for
> consistency with the other integrations and will light up if InPost ever
> exposes an ETA.

## Pickup points

Off by default — turn on **Show pickup points as entities** in the options.

| Entity | Description |
|---|---|
| `binary_sensor.inpost_<phone>_parcel_in_<code>` | One per pickup point, named after the point's code. `on` while at least one parcel of yours waits inside, `off` once you collect it. Attributes: `pickup_point`, `count`, `parcels` (barcodes), `address`, `location_description`. |

The sensor only reports InPost's own data, so there is nothing to press: an
automation triggers on it going `on`, and the state clears itself when you
collect the parcel. A pickup point gets its sensor the first time a parcel of
yours waits there and keeps it afterwards (state `off`), so a "my parcel is
finally in the locker" automation can be written once and never touched again;
disable or delete the entity in the registry if you no longer want that point.
Only parcels you are **receiving** count — a parcel you send never turns a
sensor on.

## Parcel status reference

The `status` field is the carrier-agnostic enum shared by the whole integration family:

| Status | Meaning |
|---|---|
| `registered` | The sender announced the parcel; not in the network yet |
| `in_transit` | Moving through the network, including customs |
| `out_for_delivery` | With the courier, or on its way to your locker |
| `at_pickup_point` | **Waiting for you in a Paczkomat or point** |
| `delivered` | Collected |
| `returning` | Going back to the sender |
| `problem` | InPost reports an exception (failed delivery, expired pickup, …) |
| `unknown` | A status we have not mapped yet |

InPost's own detailed status string is always available as `raw_status`. When a parcel is waiting for you, the `pickup_point` attribute holds the Paczkomat name.

## Events

The integration fires these on the event bus (also available as device triggers on the InPost device):

| Event | When |
|---|---|
| `inpost_parcel_registered` | A new parcel appears in your inbox |
| `inpost_parcel_status_changed` | A parcel's canonical status changes (`old_status` / `new_status` in the payload), except the final hop to delivered |
| `inpost_parcel_delivered` | A parcel is collected |

Every payload is the full normalised parcel plus the hub's `device_id`. Events are suppressed on the first refresh after start-up.

## Examples

Ready-to-paste automations live in [`examples/`](examples/) — including notifying a phone when a parcel is ready to collect.

### Community Lovelace cards

Third-party cards that work with this integration's sensors:

- [jonisnet/ha-parcel-card](https://github.com/jonisnet/ha-parcel-card)
- [klaptafel/ha-package-tracker-card](https://github.com/klaptafel/ha-package-tracker-card)

## Debugging

```yaml
logger:
  logs:
    custom_components.inpost: debug
```

## How you can help

InPost describes a parcel's state with a detailed status string — `ready_to_pickup`, `out_for_delivery`, `collected_by_customer`, and dozens more. This release maps the documented set, but the list is not guaranteed complete.

An unrecognised status still lands the parcel in a sensible bucket (via InPost's coarse status group) rather than breaking, and writes one line to your log:

```
Unrecognised InPost status — help us map it. Open an issue and paste this line: …
  status=some_new_status → reported as 'unknown'
```

[Opening that issue](https://github.com/ha-parcel-integrations/ha-inpost/issues/new?template=unrecognised_status.yml) with the logged line is all it takes. Equally useful: a status that reads *wrong* rather than unknown — say a parcel marked delivered while it is still in the locker.

## Troubleshooting

- **A parcel shows `unknown`** — its status is one we do not map yet; see [How you can help](#how-you-can-help).
- **Home Assistant asks me to sign in again** — InPost sessions expire; open the new sign-in link, sign in and paste the address back, and everything resumes. This is normal, not a fault.
- **The address bar never shows `…/callback?code=`** — some browsers move on from that page straight away. Open the browser's developer tools (F12) on the **Network** tab with *Preserve log* on, sign in again with the same link, and copy the URL of the `callback` request.
- **"That sign-in was for an InPost account in a different country"** — your browser was probably still signed in to another InPost account and skipped the sign-in. Open the link in a private window and sign in with the right account.
- **"That sign-in was for a different InPost account"** during a reauth — sign in with the phone number this entry was set up with, or remove the entry and add the other account separately.

## Related integrations

This integration is part of [**ha-parcel-integrations**](https://ha-parcel-integrations.github.io/) — a family of
parcel-carrier integrations that all publish the same canonical parcel format,
statuses and events.

- [**Parcel Aggregator**](https://github.com/ha-parcel-integrations/ha-parcel-aggregator) rolls every installed carrier
  up into one set of sensors.
- Browse [the organisation](https://ha-parcel-integrations.github.io/) for the current list of supported carriers.

## Disclaimer

This is an independent, community-built project. It is not affiliated with, endorsed by, sponsored by, or supported by InPost, Home Assistant, or any other third party referenced in this project. Please don't contact InPost for support with this integration.

All third-party trademarks, trade names, product names, logos, and other brand assets are the property of their respective owners. References to them are solely to identify the relevant carrier or service and do not imply affiliation, sponsorship, or endorsement. Nothing in this project grants or implies any licence or right to use third-party brand assets.

This integration may rely on public, unofficial, or undocumented carrier interfaces, accessed with your own account or API key where required. These may change or be withdrawn without notice and may be subject to InPost's terms. Data is sent only to InPost's own services or those of its group; this project operates no servers of its own. You are responsible for ensuring that your use complies with applicable law and those terms. Use is at your own risk; see the [licence](LICENSE) for warranty limitations.

This integration talks to the same private mobile API the InPost app uses.

## Contributing

Pull requests and issues are welcome. Please open an issue before
submitting a large change.

## License

[MIT](LICENSE)
