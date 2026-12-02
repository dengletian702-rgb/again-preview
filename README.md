# Private preview

A hackathon prototype page. The page is encrypted in the browser and needs a password to open.

完整的本地启动步骤、代码入口、NFC 流程和验证方式见[中文开发指南](docs/development.md)。

## Local data-backed preview

Use Python 3.11+ and install `requirements.txt` in a virtual environment.
From the repository root:

```sh
python manage.py migrate
python manage.py seed_preview
python manage.py import_preview_plans --owner puru-admin
python manage.py runserver --insecure 127.0.0.1:8766
```

The server and static-file option above are for local development. Open `/app/` for events, `/me/` for your stickers, and `/manage/` for staff. The original six password-protected pages are served at their original paths on this port. Unlocking one connects the original navigation and activity cards to the database. The desktop **My space** menu and the original mobile menu open **My plans**, **Calendar**, **Footprints** and **My Puru**. Joining a plan fills the itinerary and monthly calendar. Published member plans appear in the original list. Staff enter separately at `/manage/`; **Edit site content** opens the homepage in editorial mode (append `?edit=1` to another original page to edit that page). Photos and copy can be overridden by a staff member with content permissions. The original map uses the eight fixed prototype locations. The original chat and sticker configurator remain demos. Personal QR cards in My Puru work without a sticker. Confirmed co-attendees can privately choose Again after a plan ends, then invite a mutual match to a future plan.

SQLite, uploaded artwork, the session signing key and local demo access details are stored together in `../.again-data/` by default. Set `PURU_DATA` to change the location. The sample accounts, artwork and claim code are for local trials. The import uses the eight visible event identifiers and copies the schedule, venue, category and capacity. Sample headcounts are excluded. The specified account is their local administrative owner.

| Relationship | Source of truth |
| --- | --- |
| The sticker in my account | Sticker.owner → account. Each physical sticker points to its Variant and artwork. |
| Fields someone sees after a tap | Profile sharing preferences. An unclaimed sticker requires a separate one-time code to bind. |
| The avatar I see highlighted | Encounter(viewer, subject), unique in that direction. Compare with the members enrolled in the current event. The tap can precede any event. |
| Editable resources | Accounts and permissions, member profiles, assets, variants, sticker stock, events and enrollments, pages and localized original-page overrides. |

For a tag, write the HTTPS URL ending in `/t/<public_token>/` on a domain reachable from the phone. Keep the claim code with the packaging. A browser opening a shared link produces the same result as opening the URL from NFC. The local service binds to this computer only. Run `python manage.py test` for the account, privacy and event checks. To return to the static version, stop the development server and serve the original HTML files. Preserve the data directory to keep accounts, media and scan history.

## Personal memories

A member can pin a note or photo from a joined plan once it has started. Each ticket links back to that event and can name companions selected from its roster. Pictures and tickets are served only to their owner. **Go again** opens a prefilled plan form and publishes only after the member submits it. The original sticker preview and the operational personal sticker collection both remain available. Migration `puru.0005_memorypin` adds the wall independently of existing account and enrollment data.
