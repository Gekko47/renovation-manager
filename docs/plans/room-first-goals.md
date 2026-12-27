# Room-first layout: goals and how each one is checked

Status: accepted by the owner on 2026-12-27, together with the clickable prototype. Decisions: ADR 0071.
Release: `v1.0.0-rc4`, once every goal below passes.

"Today" is the app as released in `v1.0.0-rc3`. A goal passes only when its check passes in the running
app, on a phone (390 px wide) and on a desktop (1440 px wide).

## Photos

| # | Today | Goal | Check |
|---|---|---|---|
| P1 | One photo can belong to a room and to an alternative in another room, without a warning | A photo has one place. Giving it a new place moves it | Backend test: linking a kitchen photo to a bathroom item leaves only the bathroom place |
| P2 | A photo with several products has no rule | It may serve several alternatives, in one room only | Backend test: a second room is refused |
| P3 | A photo can be saved without a room or item, and nothing says so | Saving asks for room and type. "Choose the place later" is the only way out, and only with a photo | e2e: Save stays off until room and type are chosen |
| P4 | Unassigned photos are behind a filter in Files | Photos without a place are counted on the Photos tab, on their room, and listed first on Photos | e2e: choose later, see the count, place the photo, count is gone |
| P5 | Photos are one long list | Photos are grouped by room, with a room filter and the type icon on each | e2e |
| P6 | Photos already in two rooms are not visible as a problem | They are listed under "In more than one room" for a person to decide. Nothing is moved automatically | Backend test, and unit test of the screen. The app can no longer create such a photo, so an e2e cannot either |

## Adding

| # | Today | Goal | Check |
|---|---|---|---|
| A1 | Several ways in: Add menu with five entries, Add product page, item form, alternative form, photo adder | One "Add" button and one sheet everywhere | e2e: the + button, a room and an item open the same sheet |
| A2 | The first field is a name, and it is required | Room and Type are the first two choices. Price, store and name are optional | e2e: save with only room and type |
| A3 | All items of the project can be chosen | After choosing a room, only that room's types and items are offered. Other types need "Show all types" | Unit test and e2e |
| A4 | Room and item have to be chosen again | The sheet starts with the room or item that is open | e2e |
| A5 | An item and its alternative are two separate forms | One save creates the item when needed, and the alternative | e2e |
| A6 | 6 taps for photo and price at a known store (measured for rc3) | Not more than 6 for the same task | e2e counts taps |
| A7 | "Many photos" does not ask for a room | Several photos ask "One product" or "Different products", and the room comes first. Suggestions stay in that room | Backend test and e2e |
| A8 | A capture without signal is kept and sent once | Unchanged, including captures already waiting on a phone when the app is updated | Unit test with an rc3 capture, and e2e |

## Finding

| # | Today | Goal | Check |
|---|---|---|---|
| F1 | Rooms show rows of text with a small picture | Rooms show picture tiles in two groups, "To choose" and "Chosen" | e2e |
| F2 | Items cannot be grouped | Items are grouped by room, type or status, and can be filtered by room and type | e2e |
| F3 | Types are words only | Every type has its own icon, shown on tiles, rows, photos and in the type list | Unit test: every type has an icon, and no two share one |
| F4 | An item opens with status, forms and tabs | An item opens with its alternatives as large pictures, "Choose this one" on each, and one "Add alternative" button. The rest is below | e2e |

## Words and layout

| # | Today | Goal | Check |
|---|---|---|---|
| W1 | Renovation item, renovation type, product, candidate, alternative | Six words: room, item, type, alternative, photo, store | Unit test that searches the interface for the old words |
| W2 | Bottom bar without Photos | Rooms, Items, Add, Photos, Stores | e2e |
| W3 | | No sideways scrolling at 360 px, no serious axe findings, usable by keyboard | e2e axe sweep |

## Existing data and access

| # | Goal | Check |
|---|---|---|
| D1 | Upgrading keeps every item, alternative, photo, name and type | Migration test, and `prod-boot` upgrades a real `v1.0.0-rc3` database |
| D2 | Builders and viewers still see only what is shared with them | Permission matrix, S05 sweep and redaction tests for every new endpoint |
