# BulkPool frontend

A vanilla HTML, CSS and JavaScript app (no build step) for pooling product demand with people nearby until a supplier's minimum order quantity (MOQ) is reached.

## Run it

```bash
cd ui
python3 -m http.server 8765      # or: npx serve .
# open http://localhost:8765
```

`localhost` and HTTPS are needed for the service worker (offline mode), camera and geolocation. Opening `ui/index.html` directly from disk also works, without those three features.

## Three ways to use it

BulkPool opens straight to Overview. **Nobody has to log in to look around.**

| Mode | How you get there | What it can do |
|---|---|---|
| **Guest** | Just open the app | Browse pools, the map, pool details, About and the FAQ. Read-only. |
| **Demo** | "Explore the local demo" on the login page, or the link `#demo` | The complete app on sample data (join pools, post, message, delete orders, edit profile). Everything is saved only in this browser, under its own `bp:demo:` storage prefix, and never touches the server. "Exit demo" returns to guest browsing. |
| **Member** | Log in or create an account (needs the server) | Everything above, saved to your account through the REST API. |

**Login is asked for only when it is needed.** Joining a pool, posting or editing a request, messages, orders, profile, verification and settings need an account (or the demo). If a guest tries one of these they land on the login page with a short reason ("Log in to join Mechanical Keyboards"), and after logging in or entering the demo they are sent back to what they were doing. Protected links show a small lock in the sidebar while logged out.

**Without a server** (`apiBase` empty, the current state) guests see the bundled sample pools, read-only. Log in, sign up, one-time codes, password reset, phone verification and account deletion cannot work yet, so they say so plainly and change nothing. The login page offers the demo as the way to try the full app.
**With a server** guests see public pools from `GET /pools`, and members' data comes from the API.

## Configuration (`ui/js/config.js`)

| Key | Purpose |
|---|---|
| `apiBase` | Backend base URL. Empty means no server: guests see sample pools and only the local demo can be used interactively. |
| `geocoder.provider / apiKey` | With a Geoapify key, address suggestions appear while typing. Without one the app uses public Nominatim, which forbids type-ahead, so suggestions appear on Search/Enter (rate limited to 1 request per second and cached). |
| `mapStyle` | Vector basemap style URL. Default is OpenFreeMap (no key). If it cannot load, the map falls back to a plain background and still shows markers. |
| `defaultLocation` | Starting area. The user's choice is remembered. |
| `supportEmail`, `maxUploadMB`, `allowedUploadExt`, `otpResendSeconds` | Self-explanatory. |

## Project structure

```
ui/
  index.html            app shell (sidebar, topbar, footer, mobile nav, modal and toast roots)
  styles.css            original stylesheet (fonts and contrast raised for readability)
  css/extra.css         new components, map, forms, pages, WCAG AA contrast fixes
  css/fonts.css         self-hosted Space Grotesk (works offline)
  js/config.js          runtime configuration
  js/utils.js           helpers and icons
  js/data.js            state, derived values, demo adapter and live REST adapter
  js/components.js      toasts, modals, confirm, state blocks, form helpers
  js/geo.js             geocoding and MapLibre helpers (map, mini map, location picker)
  js/layout.js          hash router with params, route guard, chrome, drawer, shared modals
  js/pages/*.js         one module per screen group
  vendor/               MapLibre GL JS 4.7.1 (BSD-3, vendored so the map works without a CDN)
  sw.js, manifest.webmanifest, offline.html, icons/    PWA
tests/                  Playwright end-to-end tests
```

Scripts are classic (non-module) files loaded in order, so the app still opens from `file://`. UI code reads state through `BP.sel` selectors and changes it only through `BP.data` methods, which is the seam where a backend plugs in.

## Routes

Public: `#home`, `#map` (`?pool=ID`), `#order?id=ID`, `#about`, `#help`, `#login`, `#signup`, `#forgot`, `#demo`.
Needs an account or the demo: `#participate?id=ID`, `#post` (`?edit=ID`), `#messages` (`?chat=ID`), `#orders`, `#profile`, `#verify`, `#settings`.
Login, sign up and forgot password render as standalone pages without the app shell and accept `?next=#route&reason=...`. Unknown routes show a 404 page.

## Backend contract (live mode)

`GET /pools` must be callable **without** a token (it feeds guest browsing). All other requests send `Authorization: Bearer <token>`. Errors should return `{ "detail": "message" }` (a string) so the message is shown to the user.

| Method and path | Body or response |
|---|---|
| `POST /auth/login` | `{email,password}` returns `{token,user}` |
| `POST /auth/signup` | `{name,email,password}` returns `{token,user}` |
| `POST /auth/otp/request`, `POST /auth/otp/verify` | `{email}`, `{email,code}` returns `{token,user}` |
| `POST /auth/password/reset` | `{email}` |
| `POST /auth/logout` | none |
| `GET /me` | `{id,name,email,phone,location,bio,avatar,emailVerified,phoneVerified,memberSince,settings}` |
| `PATCH /me` | any subset of the profile fields |
| `DELETE /me` | deletes the account |
| `PUT /me/settings` | `{milestones,buyerMessages,sellerMessages,publicPosts}` |
| `POST /me/verification/phone`, `POST /me/verification/phone/confirm` | `{phone}`, `{code}` |
| `GET /pools` | `{items:[Pool]}` |
| `POST /pools`, `PATCH /pools/:id` | multipart: `data` (JSON string of pool fields) plus `files` |
| `POST /pools/:id/join` | `{quantity,note}` |
| `DELETE /pools/:id/membership` | leave a pool (only valid before MOQ) |
| `GET /orders` | `{items:[{poolId,quantity,ref,note,joinedAt}]}` |
| `GET /conversations` | `{items:[{id,name,subtitle,initials,role,kind,poolId,unread,muted,archived}]}` |
| `POST /conversations/:id/read` | none |
| `GET /conversations/:id/messages` | `{items:[{id,text,mine,createdAt}]}` |
| `POST /conversations/:id/messages` | `{text}` returns `{id}` |
| `POST /support/disputes` | `{poolId,type,description}` returns `{id}` |

`Pool`: `id, name, subtitle, description, cat, qty (units requested), goal (MOQ), tiers [{minQty,unitPrice}], locationLabel, city, lat, lng, deadlineDate (YYYY-MM-DD), createdAt (ms), owner, ownerId, members, participants [{name,qty}], link, tracking, attachments, thumb`.

## Map

MapLibre GL JS with clustered GeoJSON, pill markers per pool (colour shows Open, Near MOQ at 80% or more, MOQ reached), cluster bubbles that zoom in on click, optional heatmap, radius filter (1 to 50 km) drawn on the map, "Near me" using browser geolocation with clear permission and timeout messages, address search, a details panel, and a list that always matches the visible area. The Post form has a click-or-drag pin picker with reverse geocoding.

## Accessibility and responsive behaviour

Skip link, visible focus rings, labelled form fields with inline errors tied by `aria-describedby`, live regions for status messages, focus-trapped modals that close on Escape and return focus, keyboard-operable suggestion lists, reduced-motion support and 44px touch targets. An axe-core WCAG 2.0 A/AA scan reports no violations on the app screens and on the guest, login, signup and forgot-password pages. Layouts were checked at 1440, 820 and 390 px wide.

## Tests

```bash
pip install playwright && playwright install chromium
cd ui && python3 -m http.server 8765 &
python3 tests/e2e_demo_mode.py          # 71 checks: the full app in the local demo
python3 tests/e2e_guest_and_auth.py     # 51 checks: guest browsing, gated actions, login/signup/forgot, demo isolation
python3 tests/e2e_live_mode_mocked.py   # live-mode adapter against a mocked API (guest, login, next redirect, expiry)
```

## Known limits

- No backend exists yet, so live mode is verified only against a mock. Real sign in, OTP, verification, deletion and file upload need the server.
- Real-time chat updates, web push notifications and a typing indicator need server support (WebSocket or push) and are not implemented. Messages load on open.
- The ID scan screen only previews the camera on the device. Nothing is uploaded or checked.
- Map tiles, Geoapify and Nominatim need internet. They were exercised with mocks, not the real services.
