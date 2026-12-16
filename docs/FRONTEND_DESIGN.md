# LaneGuard Frontend Design

## Visual tokens

The dashboard uses the requested Cream + Burgundy + Dusty Pink palette:

| Token | Value | Use |
|---|---|---|
| `--cream` | `#F4ECDF` | Page background, panels and light surfaces |
| `--burgundy` | `#50121F` | Main text, contrast, active navigation and camera stage |
| `--dusty-pink` | `#BD96A1` | Hero tint, highlighted “Guard”, primary actions and light card accents |

Panel, card and border tones are restrained blends of these three exact colors. The header omits the APSI project label. The dashboard has two modes: Live Camera and Video Analysis. Model-reference and limitations content is omitted from the website; technical details remain in project documentation.

## Intro sequence

`LaneGuardIntro` is a React overlay above the already-mounted application. It scans the wordmark with a CSS magnifier, brings in a small inline SVG car, and opens top/bottom shutters along a zipper-like horizontal track. It uses CSS animations and does not add a runtime package. The dashboard's backend health request and active application state are not restarted when the intro completes.

The car, wordmark and intro transition use the same burgundy, cream and dusty pink palette. The first eligible view in a browser session plays the animation. Skip, Escape, and the header's Replay intro control are available. Initial loading skips the cinematic sequence when `prefers-reduced-motion: reduce` is active; replay uses only the brief reduced-motion transition. While the overlay is active, the dashboard is inert and hidden from assistive technology, with focus moved to Skip intro.

## Existing data flows

The redesign consumes the existing FastAPI endpoints and WebSocket packet format. Live camera selection, the single-in-flight frame sender, annotation display, lane state and metrics remain in `LiveCameraPanel`. Upload validation, session polling, report retrieval, annotated playback, and JSON/CSV downloads remain in `VideoUploadPanel`. The WebSocket error type now accepts the backend's existing `error` field in addition to `detail`; no server response or API contract was changed.

## Responsive and accessible behavior

The live/report grids collapse below 900 px, navigation and controls reorganize below 700 px, and metric cards collapse to one column on narrow phones. The camera stage keeps a dark burgundy background so the footage and lane overlays remain distinct. Buttons, tabs, forms, and panel landmarks have keyboard focus indicators and accessible names. The root honors the browser's reduced-motion preference for CSS transitions and the intro sequence.

No animation or icon dependencies were added; icons and the car are inline SVG, with styling in `frontend/src/styles.css`.
