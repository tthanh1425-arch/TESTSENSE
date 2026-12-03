# TextSense frontend

## Run locally
1. Extract this folder.
2. Open it in VS Code.
3. Start the existing backend/API service used by the project.
4. Serve this folder through a local web server and open `index.html`.

The interface expects the existing backend endpoints and model workflow to remain available. The recent-analysis rows on the home page are illustrative UI data, not live history.

## Current visual update
- Rebuilt the home page composition with a three-column CSS Grid matching the supplied reference: mascot on the left, heading in the center, analysis status on the right, input panel below the heading, and recent-analysis table below.
- Replaced the small hero illustration with a high-resolution mascot PNG cut out to transparent background.
- Upscaled and sharpened the other mascot states for their existing display sizes.
- Uses a restrained denim blue, sage, warm cream, and honey palette.
- Uses compact rectangular labels instead of pill badges.
- Keeps borders limited mainly to form fields. Cards rely on surface contrast and soft shadows.
- Removes decorative divider lines and includes microcopy beneath key homepage controls.

## Main files
- `index.html`: page structure
- `style.css`: layout, responsive rules, visual design
- `app.js`: existing application behavior
- `hero-preview.js`: homepage quick-entry bridge
- `csv_viewer.js`: CSV preview support
- `model_weights.json`: existing model weights
- `media/`: mascot and interface images


## V4 layout refinement
- Homepage hero is now a two-column introduction: project statement on the left and the existing high-resolution mascot illustration on the right.
- Removed the static "Đang phân tích..." card because it implied a process was running when no analysis had been started.
- Moved the live API/model health indicator into the header beside the login controls.
- Promoted the quick analysis form to a centered, full-width primary interaction.
- Kept the recent-analysis preview directly below the form and the three-step workflow/label explanation after it.
- Updated homepage label descriptions to use the project framing: discrimination by race and gender.
- Preserved the existing IDs, backend API calls, model files, CSV viewer, tabs, history, statistics, login, and mascot-state assets.
- The homepage recent rows remain illustrative sample rows, as before.


## V5 — illustrated landscape background
- Added `media/textsense-landscape-background.svg` as a separate, editable vector background asset.
- The background uses warm ivory, pale blue cloud/mountain silhouettes, rolling hills, subtle foliage, stars, and small social-message motifs based on the supplied visual reference.
- Applied as a fixed decorative layer behind the interface; cards and controls remain independent UI components.
- The existing mascot illustrations in `media/` are not modified or redrawn.


## V6 — landscape background and desktop width
- Applied `media/textsense-landscape-background.svg` as the full-page background.
- Increased desktop content containers to a maximum width of 1500px.
- Kept the landscape artwork behind the cards; cards remain readable, translucent surfaces.
- Kept separate mobile/tablet sizing rules.
- If the page still appears unusually small in the browser, reset browser zoom to 100% with Ctrl+0. The supplied screenshot appears to show browser zoom below 100%.


## V7 — visual balance correction
- Reduced the oversized hero panel to a responsive 340–410px desktop height.
- Tightened heading, mascot, CTA and hero spacing.
- Kept the original mascot state artwork; no mascot redraws or recoloring.
- Constrained the main analysis form to a readable 1080px maximum width.
- Centered and widened the recent-analysis table and workflow cards.
- Preserved the illustrated landscape SVG behind the content panels.
- Added mobile-specific layout adjustments.


## V8 — fixed background while scrolling
- Set the landscape SVG background to `background-attachment: fixed`.
- The background stays stationary in the viewport while page sections scroll.
- Applied fixed behavior for desktop and mobile layouts.
- Updated the stylesheet cache-busting version to V8.
