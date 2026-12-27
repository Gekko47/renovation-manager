# ADR 0071: Room and type first, one place per photo

- Status: accepted (2026-12-27)
- Date: 2026-12-27
- Requested and approved by the owner. Goals and checks: `docs/plans/room-first-goals.md`
- Amends the glossary of `docs/UX_GUIDE.md`, ADR 0066 (product form) and ADR 0070 (many photos)

## Context

The owner tried `v1.0.0-rc3` and found that a photo could belong to a room and to an alternative in
another room, that lists had no grouping, and that adding things asked for too much and used too many
words for the same thing.

## Decision

1. **One place per photo.** Rooms, items, alternatives and prices are places. Stores, visits and orders
   are not: a photo can show where it was taken and still have one place. Linking a photo to a new
   place removes the old one in the same transaction. The registry in `apps/media/targets.py` holds the
   rule, so the media app still does not import higher layers.
2. **One exception.** A photo that shows several products may serve several alternatives in one room.
   Only the "Different products" sorting uses it.
3. **"Choose the place later" keeps the room.** The room link is marked `needs_place`. A photo without
   a place is a photo with no link, one with a marked room link, or one whose product has no item.
4. **Photos already in more than one room are not changed.** They are listed, and a person decides.
5. **Types have a kind.** `Category.kind` says what a type is (flooring, tiles, sofa and so on), so the
   interface can show an icon and suggest types that fit a room, also when a type is renamed. The
   migration sets it from the known names and adds missing types. It renames and deletes nothing.
   Which types suit a room is a suggestion in the frontend, not a rule on the server.
6. **Names are optional when adding.** The server fills in the type name for an item ("Flooring", then
   "Flooring 2" in the same room) and the item name with a number for an alternative ("Flooring 1").
   An existing name cannot be made empty.
7. **Photos are read through one new endpoint,** `photos/`, in the products app, because the place of
   a photo needs rooms, items and alternatives. It returns only what the member may see.

8. **Phones start on Rooms.** Stores was the first screen on a phone (ADR 0055). The remembered tab still wins.
9. **One Add sheet replaces the other forms for adding.** Creating an item accepts an `Idempotency-Key`, like
   alternatives already did (ADR 0066), because one save can now create both. The visit wizard no longer
   creates items. "Fill in from a web page" and the detailed fields are under Edit on the alternative.

## Alternatives

- **Refusing a second place** instead of moving the photo: the person would first have to find and
  remove the old place.
- **Resolving photos in two rooms automatically:** the app cannot know which room is right.
- **A place column on the photo:** links already carry order and cover picture, and the export and
  visibility rules read them.

## Consequences

- API clients that linked one photo to two rooms now get one place.
- Working out places reads all visible photos of the project in a fixed number of queries. This is fine
  for a household and has to be revisited for tens of thousands of photos.
