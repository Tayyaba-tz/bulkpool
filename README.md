# BulkPool

BulkPool is a community group-buying product concept. It helps people with similar product requests coordinate their demand, see progress toward a supplier’s minimum order quantity (MOQ), compare quantity-based pricing, and communicate with sellers and other participants.

> **Project status:** the repository currently contains a static frontend prototype and a backend feature specification. The frontend interactions are demonstrations; the production backend described below has not been implemented in this repository. Do not use the prototype for real authentication, identity verification, orders, payments, shipping, or supplier commitments.

## Contents

- [Product scope](#product-scope)
- [Frontend screen inventory](#frontend-screen-inventory)
- [Frontend feature scope](#frontend-feature-scope)
- [Backend feature requirements](#backend-feature-requirements)
- [Current implementation status and limitations](#current-implementation-status-and-limitations)
- [Run the frontend prototype](#run-the-frontend-prototype)
- [Project files](#project-files)
- [Integration decisions still to make](#integration-decisions-still-to-make)
- [Navigation documentation](#navigation-documentation)

## Product scope

BulkPool is intended to make pooled purchasing understandable and member-led. A requester publishes the product, location, amount needed, supplier MOQ range, and optional quantity/price tiers. Other users can express interest; the group can follow demand and discuss the next step. A pool reaching its MOQ does **not** place an order automatically.

The project has two scopes:

1. **Frontend prototype:** responsive screens, navigation, representative mock data, and simulated client-side actions.
2. **Backend requirements:** production account and session security, persisted pools and orders, matching, supplier quotes, geospatial services, messaging, notifications, uploads, background jobs, moderation, auditability, and operations.

The backend list in this README records the supplied requirements. It is not a claim that those services or APIs currently exist.

## Frontend screen inventory

The UI has 14 hash-routed screens. The sidebar is available on desktop and in the mobile drawer; the mobile bottom bar exposes Home, Map, Post, Orders, and Profile.

| Screen | Route | Primary entry points |
|---|---|---|
| Overview / Home | `/` or `#home` | Default landing page; Home in the mobile bar |
| Messages | `#messages` | Sidebar/drawer, support actions, participation completion |
| Current orders | `#orders` | Sidebar/drawer or Orders in the mobile bar |
| Order info | `#order` | Product/pool cards, map markers, order rows, pool links in chat |
| Participate with the seller | `#participate` | Participate action on another member’s post |
| Demand map | `#map` | Sidebar/drawer, mobile bar, Home map actions |
| About Us | `#about` | Sidebar/drawer |
| My profile | `#profile` | Header account control, sidebar/drawer, mobile bar |
| Post a request | `#post` | Sidebar/drawer, mobile Post action, Home CTA, About Us CTA |
| Login | `#login` | Profile → Account access → Log in / switch account; Sign up tab |
| Sign up / Register | `#signup` | Profile → Account access → Create account; Login tab |
| Get Help / Dispute | `#help` | Sidebar/drawer |
| Verification | `#verify` | Sidebar/drawer or My profile |
| Settings | `#settings` | Sidebar/drawer or My profile |

### Main navigation paths

- **Home → Product → Order info.** Pool titles/cards open the relevant pool. Map markers and Current orders rows also lead to Order info.
- **Home → Participate → Messages.** The participation form records a mock quantity/note and opens that product’s participant group chat. This does not create a real order.
- **Home → Post → Home.** Posting creates a browser-local demonstration listing; its owner sees an Edit button.
- **Messages → Conversation or Product group.** Filter the conversation list by All, Buyers, or Sellers; product group rooms are states within Messages, not separate routes.
- **Profile → Settings / Verification / Login / Sign up.** Login and Sign up also link to one another, and successful demo form submission returns to Home.
- **About Us → Post.** Help can open a support conversation in Messages.

See [BulkPool_Navigation_Guide.md](BulkPool_Navigation_Guide.md), the [flowchart image](navigation-flowchart.png), and its editable [Mermaid source](navigation-flowchart.mmd) for the full screen-by-screen paths.

## Frontend feature scope

The frontend feature brief describes the following experience.

### App shell and shared interactions

- Sidebar destinations: Overview, Demand Map, Current Orders with a count, Messages with an unread count, Post a Request, My Profile, Verification, Get Help / Dispute, About Us, and Settings.
- Top bar with breadcrumb, location selection, and notification control.
- Hash-based page navigation; responsive desktop, tablet, and mobile navigation. On tablets the sidebar collapses to icons, while the mobile layout uses a bottom bar and drawer.
- Toasts and modals for notifications, location selection, new messages, joining a pool, and conversation options.
- Footer, PWA installation support, loading states, and offline messaging are part of the feature scope. PWA/offline behavior is not currently wired up in the static prototype; see [Current implementation status and limitations](#current-implementation-status-and-limitations).

### Login and Sign Up

- Separate Login and Sign Up pages without the main app shell.
- Tabs/links between **Log In** and **Create Account**.
- Name, email, and password on sign-up; email and password on login.
- Email OTP delivery and OTP-based login, validation, and clear error messages.

### Overview / Home

- Welcome section with **Post a Request** and **Explore the Map** actions.
- Four summary/statistics cards and a **Your Pool Effect** card.
- Search across product pools, category chips, MOQ-status and distance filters, and a Reset action.
- Pool cards with status, the owner’s **Your Post** label, MOQ progress, units remaining, and Participate or Edit Post actions.
- Empty results state, Current Orders summary, and nearby-pools map preview.

### Demand Map

- Demand markers colored by pool state: Open, Near MOQ, and MOQ Reached; legend and marker grouping/clustering.
- Heatmap toggle, zoom controls, radius filter, and Near Me action.
- Address search with suggestions and map recentering when an address is chosen.
- Marker detail panel and nearby results list that updates with the visible map area.
- Post Demand and Change Location actions.

### Post a Request and Participate

- Create and edit product requests with name, description, product URL, category, quantity, supplier MOQ range, delivery location, target date, and tracking preference.
- Quantity-based supplier price breaks, optional reference file uploads with previews/removal, similar-request suggestions, and posting tips.
- Post Request and Save Changes actions.
- Participation screen with product/seller details, total group demand, desired quantity, optional note, consent checkbox, and Participate / Update Participation actions.

### Order information and Current Orders

- Order information includes pool/product details, total demand, MOQ, estimated bulk price, progress, activity timeline, organizer details, Message Organizer, participant list and Chat links, a confirmation dialog for Join This Pool, and Back to Orders.
- Current Orders includes summary cards, search, All / Gathering / MOQ Reached / Action Needed tabs, and rows with product request, MOQ progress, deadline, status, and Details links.
- Deleting an order is allowed only before its pool reaches MOQ; the backend must enforce the same rule. Show an appropriate empty state when there are no orders.

### Messages

- Searchable conversation list, All / Buyers / Sellers filters, unread indicators, and a separate list of product group chats.
- Chat view with pool name, View Pool link, message bubbles and times, composer, and Send action.
- New Message modal, conversation-management options, and mobile switching between conversation list and chat window.

### Profile, Verification, Help, Settings, and About Us

- **My Profile:** profile picture, tags, statistics, editable personal details, Save Changes, recent activity, Complete Verification, Log Out, and Delete Account.
- **Verification:** phone number, Send Code, Confirm Number, scan animation/preview, Start Scan, and Scan Again.
- **Get Help / Dispute:** expandable FAQs, Message Support, contact methods, and Open a Conversation.
- **Settings:** separate switches for pool progress, buyer, and seller notifications; control visibility of the user’s posts; Save Settings.
- **About Us:** introduction, three-step working process, MOQ explanation, and user-safety/trust note.

## Backend feature requirements

The backend scope below is derived from the supplied backend feature brief and is a requirements roadmap, not implemented functionality.

### 1. User accounts and security

- Account creation/login using email OTP, magic links, or passwords; send codes and login links by email.
- Secure session tokens, refresh, logout, login-attempt limits, temporary lockout after repeated failures, and validation of all inputs.
- View/update profiles, delete accounts, download personal data, and persist verification records.
- Begin with phone-number OTP verification; allow more advanced methods to be added later.

### 2. Pools and orders

- Create, edit, view, search, filter, and sort pools. Update pool state automatically as demand and deadlines change.
- Support **Gathering**, **Almost There**, **MOQ Reached**, and **Expired** states.
- Let users join, change their quantity, or leave; store consent and calculate group quantity across participants.
- Show a user’s orders/status and calculate order state using demand and deadlines.
- Allow deletion only before MOQ; enforce this rule server-side so it cannot be bypassed in the client.
- Store a timeline of pool activity.

### 3. Matching system

- Find similar requests by category, location, text, and deadline; score results by similarity.
- Show suggestions while users create a post; suggest merging duplicate or near-duplicate pools.
- Match saved-search alerts to new pools and notify users. AI embeddings are a possible future enhancement, not a required first implementation.

### 4. Supplier quotes and price comparison

- Store multiple supplier quotes per pool, including quantity-based price tiers, supplier MOQ, shipping, taxes, and quote expiry.
- Calculate final per-unit price including shipping/taxes, current tier price, units remaining to the next tier, individual-vs-group price comparison, and potential savings.

### 5. Map and location services

- Return pools for the visible map bounds and by distance; show areas of high demand.
- Geocode addresses to coordinates and reverse-geocode coordinates to addresses.
- Cache location lookups, apply global map-service request limits, support a fallback provider, and count usage daily.
- Support saved favorite areas and alerts.
- Protect location privacy: show approximate public locations and exact locations only to authorized group members.

### 6. Messaging and real-time updates

- Private one-to-one chats, product-pool group chats, and read receipts.
- WebSockets for messages and pool-progress updates, with polling fallback when WebSockets are unavailable.
- Support conversations for contacting the team.

### 7. Notifications and engagement

- In-app notifications; web push, Telegram bot, and email channels. Start with email digests to avoid excessive email.
- Persist user notification preferences.
- Generate notifications at **80%** and **95%** of MOQ, **48 hours**, **24 hours**, and **2 hours** before a deadline, and when a supplier quote is added.
- Shareable pool links, referral links, attribution for users who join through them, recurring pool orders, and a profile summary of user savings.

### 8. File uploads

- Upload reference files through secure signed URLs.
- Validate file type and size and apply a separate storage quota per user.

### 9. Background tasks

- Use a scheduled-job system and a PostgreSQL-backed queue for deadline reminders, pool-state updates, email digests, cleanup of old/unneeded data, and matching saved alerts against newly created pools.

### 10. Platform operations and moderation

- Record important events such as account creation/activation, user activity, completed orders, and time-to-MOQ.
- Maintain audit logs, system/error logs, and a health-check endpoint.
- Manage schema changes with database migrations; run automated checks/tests in CI; create weekly database backups.
- Provide reporting/moderation tools for inappropriate content.
- Provide a counters endpoint for sidebar order counts and unread-message totals.

## Current implementation status and limitations

The checked-in app is a **static HTML/CSS/JavaScript prototype**. Its current screens and interactions are intended to demonstrate the experience, not replace a server:

- Hash routes render in the browser. Mock conversations, posts, profile preferences, and participation data are stored locally in the browser where applicable.
- Login, Sign Up, email OTP, phone verification, and CNIC scan interactions are simulated. No email, secure session, verification provider, or identity document is contacted or processed.
- The map screen uses illustrative/mock markers and local map artwork. There is no live map provider, address autocomplete, geocoding, heatmap, clustering, radius search, geospatial query, or location cache.
- Pool matching, quote calculation, notifications, read receipts, order deletion policy, and counts are not backed by production services.
- File selection/previews are local UI behavior; files are not uploaded to signed URLs or stored remotely.
- The current code has no `fetch`/WebSocket/service-worker implementation, PWA manifest, offline queue, or backend service. PWA installation and offline messages remain feature requirements.
- Some requested controls are also still roadmap items in the UI, including account logout/deletion/export, an order table with deletion controls, live similar-request suggestions, saved-area alerts, and full map filtering/heatmap/nearby-result synchronization. The feature-scope sections above describe requirements, not proof that each control is already implemented.
- Do not treat browser-local state as secure, shared, backed up, or authoritative. Clearing browser storage can remove mock data.

## Run the frontend prototype

The frontend has no npm/package-manager build step. Serve the project root with any static HTTP server. For example, with Python 3:

```bash
cd bulkpool
python3 -m http.server 8000
```

Then open <http://localhost:8000/>. This runs the UI only; it does not start or connect to a backend. The Space Grotesk webfont is requested from Google Fonts when an internet connection is available; the CSS fallback font is used otherwise.

## Project files

| File | Purpose |
|---|---|
| `index.html` | App shell and shared navigation layout |
| `styles.css` | Responsive visual system and screen styling |
| `app.js` | Hash routing, screen rendering, mock data, browser-local interactions |
| `manus-routes.json` | Static list of frontend page routes |
| `app.config.ts` | Project branding/configuration metadata |
| `BulkPool_Navigation_Guide.md` | Detailed screen and transition inventory |
| `navigation-flowchart.mmd` | Editable Mermaid source for the navigation diagram |
| `navigation-flowchart.png` | Rendered navigation diagram |

## Integration decisions still to make

The feature brief does not define a backend framework, primary database/schema, API contracts, email/OTP provider, map provider, push provider, Telegram integration, object storage provider, or deployment topology. Select and document these before implementing production integrations. The brief does explicitly call for a PostgreSQL queue for background jobs; it does not specify that PostgreSQL must also be the primary application database.

Before production, define the API/auth/session contract, permissions for pool members and exact location access, file limits/quotas, moderation workflow, retention/deletion and data-export behavior, notification consent, backup restoration procedures, and automated test coverage. Backend rules—especially authorization, validation, and the pre-MOQ delete restriction—must be enforced server-side, regardless of UI controls.

