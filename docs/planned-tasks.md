# Planned Tasks

These are the next collection and batch-scan changes. Decisions below are the ones to implement. Each task should stay scoped to the files named in that section.

## Keep the appraisal while moving between pages

The appraisal result disappears when the user opens Collection, because `AppraiseScreen` unmounts and takes `useAppraisal` with it. `resetAppraisal()` in `frontend/src/hooks/useAppraisal.ts` also clears the result when the report closes.

Keep the single-card and batch appraisal results in memory above the screen switch, so opening Collection, Profile, or Admin and coming back still shows the same report. Clear the result only when the user closes the report. A browser reload clears it too, because the state is not written to `localStorage` or `sessionStorage`. The preview image is a blob URL and does not survive a reload, so restoring a result without that photo is worse than starting clean.

Touch `frontend/src/App.tsx`, `frontend/src/hooks/useAppraisal.ts`, and `frontend/src/screens/AppraiseScreen.tsx`.

Done when leaving Appraise and returning shows the same report, closing the report clears it, and a reload does not bring it back.

## Confirm before removing a collection card

Removal is immediate. `handleRemoveCollectionCard` in `frontend/src/App.tsx` drops the card from state and calls `removeCollectionCard`. There is no restore endpoint.

Use one control: ask "Remove this card?" before deleting. Do not add a separate undo button. Putting a card back would mean delaying the delete or adding a restore request, and the confirm already stops the accidental delete.

Touch `frontend/src/screens/CollectionScreen.tsx` and `frontend/src/components/appraise/CollectionSelectionPanel.tsx`.

Done when Remove asks for confirmation, Cancel leaves the card in the collection, and confirming removes it as it does today.

## Pad collection card images

`.collection-card` in `frontend/src/styles.css` has `padding: 0`, so the image sits against the card frame.

Add space between the card image and the frame around it on the collection page.

Done when each collection image has visible space inside its surrounding card, in both the grid and any new list view.

## Separate the image well from the page background

`.collection-card__image` uses `--bg-soft`. In the dark theme `--bg` is `#08080c` and `--bg-soft` is `rgba(255, 255, 255, 0.04)`, so the image well blends into the page.

Use a lighter well color in both dark and light themes so the frame around the image is easy to see. `--bg-soft-strong` is the existing stronger step. A dedicated token is fine if that step is still too close to the page.

Done when the image area is visibly distinct from the page background in both themes.

## Add a list view for large collections

`CollectionGrid` in `frontend/src/components/collection/CollectionGrid.tsx` is the only layout. It renders every visible card in a four-column grid.

Keep the grid as the default. Add a list toggle on the collection page, similar to Finder's list view. Each row shows a small thumbnail, name, set, number, price, and quantity. Selecting a row still opens the same card detail.

Done when the user can switch between grid and list, the choice applies to the cards currently shown, and search and sort keep working in both layouts.

## Show 10 collection cards, then more on scroll

`GET /api/collection/` returns the whole collection in one response. Leave that request as it is.

Render 10 cards first. When the user scrolls near the bottom, append the next 10, and only when more cards remain. Set `loading="lazy"` on the images. Search and sort apply to the full collection first, then the window shows the first 10 of that filtered list.

Done when a collection larger than 10 cards shows 10 initially, scrolling reveals the rest in batches of 10, and a short list does not keep requesting more.

## Crop past the outer card border

`detect_cards` in `backend/services/card_detect_service.py` warps exactly to the detected rectangle. That crop cuts off the outer border, and the border color is part of what identifies a special printing.

Expand the detected quadrilateral outward by a small fraction of the card width and height before `warpPerspective`. Keep the output size at 630 by 880. Clamp the expanded corners to the photo so the warp does not read past the image edge.

Add a test in `backend/tests/test_card_detect_service.py` where a colored ring sits just outside the detected rectangle and is still present in the crop.

Done when the crop includes that outer ring and a photo with no detectable card still falls back to the whole frame.
