# Small drawings

Line drawings for Campit's web app. A page that has nothing to show yet, or did not load, gets one, and so does something that worked.

| Drawing | File | Made for |
| --- | --- | --- |
| <img src="tent.svg" width="96" alt=""> | `tent.svg` | The app opens. Also: no camp week is open for registration yet. |
| <img src="campfire.svg" width="96" alt=""> | `campfire.svg` | A page waits for its data, or a pull on a phone loads the app again. Also: nothing is planned for this evening yet. |
| <img src="backpack.svg" width="96" alt=""> | `backpack.svg` | A family has not signed up a camper yet. |
| <img src="pines.svg" width="96" alt=""> | `pines.svg` | The staff has not set up a camp week yet. |
| <img src="cabin.svg" width="96" alt=""> | `cabin.svg` | No cabin has been added yet. |
| <img src="bunk.svg" width="96" alt=""> | `bunk.svg` | Nobody has a bed in this cabin yet. |
| <img src="whistle.svg" width="96" alt=""> | `whistle.svg` | No counselor or other staff yet. |
| <img src="sunrise.svg" width="96" alt=""> | `sunrise.svg` | Nothing is on the schedule of this day yet. |
| <img src="canoe.svg" width="96" alt=""> | `canoe.svg` | No activity has been added or chosen yet. |
| <img src="badge.svg" width="96" alt=""> | `badge.svg` | Nobody has checked in yet. |
| <img src="first-aid.svg" width="96" alt=""> | `first-aid.svg` | No camper needs medicine today, or no health note yet. Also: no form to fill in yet. |
| <img src="postcard.svg" width="96" alt=""> | `postcard.svg` | No message or letter yet. |
| <img src="care.svg" width="96" alt=""> | `care.svg` | A free place, or help with the price. |
| <img src="search.svg" width="96" alt=""> | `search.svg` | No camper or staff member has this name. |
| <img src="signpost.svg" width="96" alt=""> | `signpost.svg` | This page is not here. |
| <img src="cloud.svg" width="96" alt=""> | `cloud.svg` | This page did not load, or there is no connection. |
| <img src="done.svg" width="56" alt=""> | `done.svg` | Something worked: signed up, checked in, picked up. |

## Rules

- A page shows at most one drawing, besides the check of something that worked. Its text says everything, because a screen reader skips the drawing (`aria-hidden`).
- A drawing is gray lines (`currentColor`) and one part in `var(--accent)`, which the app sets. It has no color of its own, so it follows the dark mode. The gray and the green in the files are for a page without the app's styles, such as this one.
- Each file has a `width`. A browser can keep an older stylesheet, and an SVG without a width fills the page.
- A motion plays once and is over in about a second. Only what waits for something repeats, and nothing moves for a visitor who asks for less motion.
- The cross on the first aid kit is never red: a red cross on white belongs to the Red Cross.

## How to use them

The components are in `frontend/src/components`. `drawings.css` has the sizes and the motions. It is part of the page itself, so that the opening screen does not wait for it.

| Where | How | What moves |
| --- | --- | --- |
| Nothing is here yet | `<EmptyState drawing="tent" :title="..." :body="..." />`, with at most one button inside it | Nothing |
| A page that reads data | `<LoadState :resource="...">` around the page | The campfire flickers while the page waits. A fast answer shows none of it. The cloud, with Try again, does not move. |
| Something worked | `<Drawing name="done" />`, alone or first in a line of text with the class `done-line` | The ring and then the check draw themselves. |
| The opening screen | `vite.config.js` puts `tent.svg` in `frontend/index.html`, with the styles of `src/opening.css` | The tent draws itself, then the light in it comes on. It stays until the first page is there. |
| A pull on a phone | `frontend/src/layouts/PullToRefresh.vue` | The flame grows with the pull, then flickers. |

A new drawing needs its name in `Drawing.vue`. `campit/tests/test_drawings.py` checks this and the rules above.

On a phone, scroll a short thank-you text into view when it takes the place of a long form.
