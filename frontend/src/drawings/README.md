# Small drawings

Line drawings for Campit's web app. A page that has nothing to show yet, or did not load, gets one, and so does something that worked. The app is not built yet, so nothing uses them so far.

| Drawing | File | Made for |
| --- | --- | --- |
| <img src="tent.svg" width="96" alt=""> | `tent.svg` | The app opens. Also: no camp week is open for registration yet. |
| <img src="campfire.svg" width="96" alt=""> | `campfire.svg` | A page waits for its data. Also: nothing is planned for this evening yet. |
| <img src="backpack.svg" width="96" alt=""> | `backpack.svg` | A family has not signed up a camper yet. |
| <img src="pines.svg" width="96" alt=""> | `pines.svg` | The staff has not set up a camp week yet. |
| <img src="cabin.svg" width="96" alt=""> | `cabin.svg` | No cabin has been added yet. |
| <img src="bunk.svg" width="96" alt=""> | `bunk.svg` | Nobody has a bed in this cabin yet. |
| <img src="whistle.svg" width="96" alt=""> | `whistle.svg` | No counselor or other staff yet. |
| <img src="sunrise.svg" width="96" alt=""> | `sunrise.svg` | Nothing is on the schedule of this day yet. |
| <img src="canoe.svg" width="96" alt=""> | `canoe.svg` | No activity has been added or chosen yet. |
| <img src="badge.svg" width="96" alt=""> | `badge.svg` | Nobody has checked in yet. |
| <img src="first-aid.svg" width="96" alt=""> | `first-aid.svg` | No camper needs medicine today, or no health note yet. |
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

`drawings.css` has the sizes and the motions.

| Where | How | What moves |
| --- | --- | --- |
| The opening screen, inside `<div id="app">` | `tent.svg` in an element with the class `opening` | The tent draws itself, then the light in it comes on. |
| A page that waits for its data | `campfire.svg` in an element with the classes `is-loading is-late` | The flame flickers. A fast answer shows none of it. |
| Something worked | `done.svg`, alone or first in a line of text with the class `done-line` | The ring and then the check draw themselves. |

Churchit shows its drawings in the same way. In the repository `meichthys/churchit`:

- `frontend/src/components/Drawing.vue` shows a file by its name.
- `frontend/src/layouts/PullToRefresh.vue` reads a page again when someone pulls it down on a phone.
- `churchit/tests/test_drawings.py` checks the rules above.

On a phone, scroll a short thank-you text into view when it takes the place of a long form.
