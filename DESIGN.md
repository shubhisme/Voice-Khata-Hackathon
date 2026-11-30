# DESIGN.md: Voice Khata UI

Read after `AGENTS.md` and `SPEC.md`. This file defines the look, layout and behavior of the web screens (four main screens plus Settings) and how each one connects to the backend (§12). Feature logic stays in `FEATURES/*.md`.

## 0. Scope and rules
- **Screens:** Sign in / Sign up, Dashboard, Khata (command screen), Purane Records (history), and Settings (one small form, §7b).
- **Target:** laptop only. Design for 1366×768 and up, minimum supported width 1280px. **No mobile or tablet breakpoints.** Light mode only.
- **One website, one shell:** all screens after login share the same sidebar and header. Sign in uses its own split layout but the same brand, tokens and components.
- **Three themes, one codebase:** Bahi-Khata (default), Haldi-Kesar, Neel-Mehendi. Themes change only colors, fonts, corner radius and ornament. Layout and components are identical.
- **Offline-capable build:** fonts, icons and charts are bundled in the Docker image. No CDN calls at runtime.
- **No MOCK banner.** Integration state lives on the Status page (link in the sidebar footer; it is the one existing page that is not a screen above). Where something is simulated, say so locally and honestly: a `simulated` chip on WhatsApp messages and a `Simulated phone` label on the reply box. Nothing is hidden, because the deck is checked against the code.
- **Input is text or dictation only.** Nothing on screen asks the shopkeeper to fill forms except sign up and Settings. **Ledger changes happen only by speaking or typing on the Khata screen.** Dashboard and Purane Records never edit ledger rows. The only other writes are two non-ledger ones inside Purane Records: the simulated-phone reply box (mock mode) and spoken-name aliases (§7).
- Visual reference: none yet. `docs/design-preview.html` was never added to the repo; build from this file.
- **Existing pages are folded in, not deleted.** `/phone` (simulated WhatsApp) and `/customers` (aliases) become sub-tabs in Purane Records, and `/profile` becomes Settings. The old routes redirect. Every feature built so far keeps working and stays reachable.

## 1. Brand
- **Wordmark:** `Voice` in Latin script plus `खाता` in Devanagari, on one line, same size, no space gap beyond 0.15em. `Voice` uses the heading text color; `खाता` uses the theme primary color. The wordmark stays the same in Marathi and Gujarati UI. On the sidebar's `--primary` band both parts use light colors instead (primary-on-primary would be invisible): `Voice` in `--on-primary`, `खाता` in `--on-band-accent`, at 24px/700 (large text, 3:1 minimum; all themes pass).
- **Logo mark:** a rounded square containing an open ledger with a small microphone over the spine. Build as inline SVG using theme colors.
- **Tagline:** `बोलिए, हिसाब अपने आप` (shown on sign in and sidebar header tooltip).
- **Tone of copy:** respectful ("ji"), short, Hinglish by default. Never technical jargon.

## 2. Theme tokens
Implement as CSS variables on `html[data-theme="bahi" | "haldi" | "neel"]`. Default `bahi`. Persist the choice in a cookie. The switcher is a small 3-dot control in the sidebar footer.

| Token | Bahi-Khata | Haldi-Kesar | Neel-Mehendi |
|---|---|---|---|
| `--bg` page | `#F6EEDC` | `#FFF8E7` | `#F3F6FB` |
| `--surface` cards | `#FFFBF0` | `#FFFFFF` | `#FFFFFF` |
| `--surface-2` | `#EFE3C6` | `#FFF0C9` | `#E8EEF8` |
| `--border` | `#D9C9A3` | `#F0DCA8` | `#D3DCEB` |
| `--text` | `#2A2420` | `#3A2A12` | `#14213D` |
| `--text-muted` | `#6B5D4A` | `#7A6140` | `#52607A` |
| `--primary` | `#7B1E2B` maroon | `#B34D00` burnt saffron | `#2B3A8C` indigo |
| `--on-primary` | `#FFFFFF` | `#FFFFFF` | `#FFFFFF` |
| `--accent` (fills, bars, ornament; never text) | `#B8862B` gold | `#F2B705` turmeric | `#5B7F2B` mehendi |
| `--accent-text` (accent-colored text) | `#7A5712` | `#7A5A00` | `#4A6A22` |
| `--on-band-accent` (wordmark, active bar on the sidebar band) | `#E5B65C` | `#FFE08A` | `#C9E39B` |
| `--number-ink` (amounts) | `#1F2A5A` ink blue | `#3A2A12` | `#14213D` |
| `--success` | `#2E6B3A` | `#1E7A46` | `#2E7D32` |
| `--warning` | `#935800` | `#935800` | `#A15C00` |
| `--danger` | `#B3261E` | `#C0392B` | `#C62828` |
| `--radius` | 4px | 16px | 10px |
| `--shadow` | none, 1px border | soft warm `0 6px 18px rgba(217,99,15,.12)` | `0 2px 10px rgba(20,33,61,.08)` |
| Heading font | Mukta 700 | Poppins 600 | Hind 600 |
| Body font | Mukta 400/500 | Poppins 400/500 | Hind 400/500 |
| Fallbacks (all) | Noto Sans Devanagari, Noto Sans Gujarati, system-ui | same | same |

### Contrast (calculated 2026-11-30, WCAG 2.x; not yet checked in a browser)
The first draft failed its own 4.5:1 rule in several places (Haldi's saffron button text at 3.66, warning text at 4.1 to 4.2, accent used as text at 1.8 to 3.1, and the wordmark on the band at 1.0). The tokens above are the fixed values. Rules: body and label text 4.5:1 or more; large text (24px, or 19px bold) and non-text parts 3:1 or more; `--accent` is never used for text; the focus ring uses `--primary`.

| Pair | Bahi | Haldi | Neel |
|---|---|---|---|
| `--text` on `--surface` | 14.8 | 13.8 | 16.0 |
| `--text-muted` on `--surface` / `--surface-2` | 6.2 / 5.0 | 5.8 / 5.1 | 6.3 / 5.4 |
| `--on-primary` on `--primary` (buttons) | 10.2 | 5.3 | 10.1 |
| `--primary` on `--surface` (links, wordmark) | 9.9 | 5.3 | 10.1 |
| `--danger` / `--success` on `--surface` | 6.3 / 6.2 | 5.4 / 5.4 | 5.6 / 5.1 |
| white on `--danger` / `--success` (chips) | 6.5 / 6.4 | 5.4 / 5.4 | 5.6 / 5.1 |
| `--warning` on `--surface` / `--bg` | 5.6 / 5.0 | 5.8 / 5.5 | 5.2 / 4.8 |
| white on `--warning` (limit banner) | 5.8 | 5.8 | 5.2 |
| `--accent-text` on `--surface` / `--bg` | 6.4 / 5.7 | 6.4 / 6.0 | 6.2 / 5.7 |
| `--number-ink` on `--surface` | 13.2 | 13.8 | 16.0 |
| `--on-band-accent` on `--primary` (wordmark, large text) | 5.4 | 4.1 | 7.2 |

Haldi's `--number-ink` on the turmeric highlight is 7.6. The agent re-checks these in a browser and records it in the UI status table; until then they are calculated, not verified.

**Fonts and scripts:** Poppins (Haldi-Kesar) has no Devanagari or Gujarati glyphs, so in that theme Indic text renders in Noto Sans Devanagari / Gujarati through the font stack. That is expected, not a bug. Load only the Latin subset of Poppins and the Devanagari and Gujarati subsets of Noto to keep the image small.

### Ornament per theme (pure CSS/SVG, no images)
- **Bahi-Khata:** page background faint horizontal ruled lines (`repeating-linear-gradient`, 1px every 32px, red-tinted `rgba(179,38,30,.10)`), a vertical red margin line 56px from the content edge on ledger tables, maroon "cloth" header band, square corners.
- **Haldi-Kesar:** scalloped or dotted rangoli border strip (6px) at the top of cards and the header, rounded 16px cards, turmeric highlight behind the primary number.
- **Neel-Mehendi:** subtle block-print repeat (small SVG motif, 4% opacity) in the sidebar and sign in panel, thin indigo top border on cards, mehendi-green used for positive states.

### Typography scale (laptop)
Base 16px. Page title 28/36. Section title 20/28. Body 16/24. Small 14/20 (minimum anywhere). Stat number 40/44. Hero amount on Khata 56/60, tabular numerals. Command input text 28/40.

### Spacing and shape
8px grid. Card padding 24px. Gap between cards 24px. Content max width 1120px, centered in the area right of the sidebar.

## 3. Shell (all screens after login)
```
+--------------------------------------------------------------------------------+
| SIDEBAR 240px          | HEADER 64px:  Page title        [Hindi v]  Ramesh ji  |
| [mark] Voice खाता      |-------------------------------------------------------|
|                        |                                                       |
| ▸ Dashboard            |                  CONTENT (max 1120px)                 |
| ▸ Khata (boliye)       |                                                       |
| ▸ Purane Records       |                                                       |
| ▸ Settings             |                                                       |
|                        |                                                       |
| -----------------      |                                                       |
| Sharma General Store   |                                                       |
| Theme: o o o  Status   |                                                       |
| [Logout]               |                                                       |
+--------------------------------------------------------------------------------+
```
- Sidebar: theme `--primary` band behind the logo area (Bahi: maroon cloth, Haldi: saffron with rangoli strip, Neel: indigo with block-print). Active item uses an `--on-band-accent` left bar and bold text (`--accent` is too low-contrast on the band). Keep icons from `lucide-react` (bundled).
- Header: page title left; language chip (Hindi, Hinglish, Marathi, Gujarati) switches **the UI language only**. It is stored in the cookie `vk_ui_lang`, defaults to the shop's `preferred_language`, and never changes the shop's message language (WhatsApp and replies), which is set in Settings. Owner greeting right.
- The primary action "Boliye" (go to Khata) is reachable from every screen via the sidebar and the keyboard shortcut `G` then `K`.

## 4. Screen 1: Sign in and Sign up
**Layout:** split screen. Left 55%: brand panel. Right 45%: form card centered vertically.
```
+------------------------------------+-------------------------------+
|  [mark] Voice खाता                 |   Sign in / Sign up (tabs)    |
|                                    |                               |
|  बोलिए, हिसाब अपने आप             |   Email        [____________] |
|                                    |   Password     [____________] |
|  ✓ Bolkar udhaar likhein           |   [      Andar aayein      ]  |
|  ✓ Customer ko WhatsApp confirm    |                               |
|  ✓ Yaad dilana aur UPI link        |   Naya khata kholein →        |
|                                    |   -- Demo dukaan (judges) --  |
|  (ledger + mic illustration)       |   [Sharma] [Patil]            |
+------------------------------------+-------------------------------+
```
### Sign in
- Fields: email, password. Button "Andar aayein". Errors inline in the shop language.
- Demo panel with two quick-fill buttons labelled with the demo shops (`Sharma General Store · Hinglish`, `Patil Kirana · Marathi`) that fill the demo email and password. They appear only when `GET /api/status` lists them in `demo_accounts` (empty unless `SEED_DEMO` is on). Credentials are never hardcoded in the web bundle.

### Sign up (two steps with a visible step indicator "1 / 2", "2 / 2")
1. **Account:** email, password, confirm password. Button "Aage badhein". Validate email format and password length (8 or more) before moving on.
2. **Aapki dukaan:** owner name (e.g., "Ramesh Sharma"), shop name (e.g., "Sharma General Store"), preferred language (4 radio cards: Hindi, Hinglish, Marathi, Gujarati), UPI ID (optional, with "Baad mein dalunga" skip), default credit limit (optional, default ₹2,000). Button "Khata shuru karein". The language cards are labelled "Sandesh ki bhasha" (the language of replies and WhatsApp messages). Signup itself takes email, password, shop name, owner name and language; UPI ID and credit limit are saved with a second call right after (§12.2).
- On success: create the account, log in, redirect to Dashboard in the chosen language. Dashboard shows the new-shop empty state (see §5).
- Back button on step 2 keeps step 1 values.
- Account creation uses the tenant model from `FEATURES/01-auth-multitenancy.md`.

## 5. Screen 2: Dashboard
Purpose: overview of money and who to chase. Read-only.
```
Namaste, Ramesh ji 🙏                    Sunday, 30 Nov        [ 🎤 Boliye: naya entry likhein ]
+---------------+ +---------------+ +---------------+ +---------------+
| Kul baaki     | | Aaj wapas     | | Late (overdue)| | Risky customers|
| ₹ 48,200      | | ₹ 3,100       | | ₹ 12,400 (7)  | | 3              |
+---------------+ +---------------+ +---------------+ +---------------+
+-----------------------------------+ +--------------------------------+
| Aaj kisko yaad dilana hai         | | Pichhle 30 din                 |
| Verma ji   ₹1,200   4 din late    | | [line/bar chart: udhaar vs     |
|  [Risky]   > "Verma ji ko yaad..."| |  wapas, two series]            |
| Gupta ji   ₹ 800    2 din late    | +--------------------------------+
| ...                               | | Abhi ki activity               |
+-----------------------------------+ | ✓ Sharma ji ₹450 (verified)    |
                                      | ⚑ Gupta ji ₹80 (galat hai)     |
                                      +--------------------------------+
```
- **Stat cards (4):** total outstanding, collected today, overdue (amount and count), risky customers count. Numbers use `--number-ink`, tabular figures.
- **Galat-hai strip:** when `GET /api/alerts` returns disputes, a `--warning` strip above the stat cards, for example "Gupta ji ne ₹80 ko galat bataya", linking to that customer's WhatsApp sub-tab in Purane Records. It replaces the old dispute banner.
- **All numbers come from `GET /api/dashboard` (§12.4); the page does no arithmetic.**
- **Primary CTA** top right: "Boliye: naya entry likhein" goes to Khata with the input focused.
- **Reminder list:** each row shows customer, amount, days late, reliability badge and a ghost button "Khata mein bolein" that opens Khata with the input prefilled (e.g., "Verma ji ko yaad dilao"). Does not send anything by itself.
- **30-day chart:** two series (udhaar given, payments received), bundled chart library or inline SVG, no external calls, labeled axes.
- **Activity feed:** latest 8 entries with verification state (✓ verified, pending dot, ⚑ disputed). Clicking one opens Purane Records at that entry.
- **Empty state (new shop):** illustration plus "Abhi koi udhaar nahi. Khata page par boliye: 'Sharma ji ke 450 udhaar'." with a button to Khata.

## 6. Screen 3: Khata (the command screen)
This is the core product screen. The shopkeeper dictates with **Wispr Flow** (or types) into one big box.
```
+--------------------------------------------------+ +--------------------------+
| Boliye, main likh leta hoon                      | | Kaise use karein         |
| +----------------------------------------------+ | |  1 Wispr Flow dabaiye    |
| |  Sharma ji ke 450 udhaar, kal denge          | | |    [Fn] (configurable)   |
| |  (autofocus, 28px)                           | | |  2 Bolkar chhodiye,      |
| +----------------------------------------------+ | |    text box mein aayega  |
| 🎤 Wispr Flow: shortcut dabakar boliye  [Fn]     | |  3 Enter dabaiye         |
| [ Likhein ↵ ]                      (🎙 optional) | |                          |
|                                                  | | Ye bol sakte hain        |
| ---------------- Agent reply ------------------- | |  ▸ Sharma ji ke 450...   |
| [ENTRY CARD]                                     | |  ▸ Gupta ji ne 300 diye  |
|  Sharma ji          ₹ 450   [UDHAAR]             | |  ▸ Sharma ji ka kitna... |
|  Kal tak (Sat, 28 Nov)  · Chai patti x2          | |  (tap to fill the box)   |
|  Kul baaki ₹1,230    WhatsApp: ✓ bheja gaya      | |                          |
|  [Undo]                                          | | Purani baatein kahan?    |
|                                                  | |  Purane Records mein jayein|
+--------------------------------------------------+ +--------------------------+
```
### Main column
- **Input box:** large textarea, autofocus on load and after every reply. `Enter` submits, `Shift+Enter` newline, `Esc` clears. Placeholder rotates through 3 localized example sentences. Accepts Devanagari, Gujarati and Roman text.
- **Wispr Flow hint bar** directly under the box: "Wispr Flow ka shortcut dabaiye aur boliye. Text apne aap yahan aa jayega." The shortcut label comes from `WISPR_HOTKEY_LABEL` (default `your Wispr Flow shortcut`). No hotkey is hardcoded. It deliberately has no `NEXT_PUBLIC_` prefix: that kind is frozen into the bundle at build time, and compose passes only runtime env to `web`. The web server reads it per request; document it in `.env.example` and add it to `web.environment` in compose.
- **Optional mic button** (browser recording, Groq STT). Disabled with tooltip when `integrations.stt.mode` from `GET /api/status` is `mock`. Never required.
- **Submit button** "Likhein ↵" in `--primary`.
- **Result states** (render below the box, newest on top, last 5 kept on screen):
  1. **Loading:** skeleton card with "Samajh raha hoon…".
  2. **Saved entry card (add udhaar / payment):** customer name, direction chip (UDHAAR in `--danger` tone or JAMA in `--success` tone), hero amount, items, promise date in readable form, balance after, WhatsApp status chip (`bheja gaya`, `verified ✓`, `galat hai ⚑`, `undeliverable`, `simulated`) and a persistent **Undo** button (calls the card's `undo.path`). The chip comes from `confirmation` and `whatsapp_status` on `GET /api/entries/{entry_id}`; the confirmation is sent after the turn commits, so the card first shows `queued` or `bheja gaya`, then refreshes every 10 s for 2 min while the tab is visible and the state is not final (`verified`, `galat hai`, `undeliverable`). Multi-entry input renders one card per entry, stacked.
  3. **Clarification card:** a question ("Kaunse Sharma ji? Gali wale ya dukan ke saamne wale?") with tappable answer chips; also answerable by typing in the box. A chip submits its position number (for example `2`) as the next turn, which the backend already accepts; the options come from the `clarification` card (§12.4, B-8).
  4. **Credit-limit warning banner** inside the entry card (white text on `--warning`), shown from the card's `limit_warning` field (§12.4, B-9): "Limit ₹2,000 paar. Abhi ₹2,350." Entry is still saved.
  5. **Query answer card:** big balance number, last 5 entries, promise date, reliability badge, plus an optional "Bol kar sunayein" read-aloud toggle.
  6. **Summary card:** today given, returned, net, total outstanding, top 3 pending.
  7. **Error card:** "Samajh nahi aaya, dobara boliye." with the original text kept in the box.
- **Entry card ornament per theme:** Bahi: ruled-paper card with maroon top rule; Haldi: rounded card with scallop border and turmeric amount highlight; Neel: white card with indigo top border and green tick accents.

### Right help column (320px, sticky)
- **"Kaise use karein"** three numbered steps (above).
- **"Ye bol sakte hain"** three tabs: Likhna, Poochna, Sudhaar. Each lists 3 example sentences in the shop's language; clicking an example fills the input (does not submit).
- **"Purani baatein kahan?"** short text and a button that goes to Purane Records.
- **"Aaj ke entries"** small counter (`today_entry_count` from `GET /api/dashboard`) and the last 3 entries as one-liners (`GET /api/entries?date_from=<today>&limit=3`).

## 7. Screen 4: Purane Records
Two tabs: **Baatcheet** (conversation history) and **Customer khata**. Ledger rows are read-only here; the only writes are the simulated-phone reply and spoken-name aliases (sub-tabs below). A hint at the top: "Kuch badalna ho to Khata page par bolein."
```
[ Baatcheet ]  [ Customer khata ]                 Search [_______]  Date [v] Customer [v] Type [v]

BAATCHEET                                             CUSTOMER KHATA
-- Aaj --                                             +----------------+ +---------------------------+
                  Sharma ji ke 450 udhaar, kal..  >   | Search         | | Sharma ji    ₹1,230 [Watch]|
 < Saved: Sharma ji ₹450 · baaki ₹1,230 · ✓           | Sharma ji 1,230| | +91 ••••• 4321 · Hindi     |
-- Kal --                                             | Verma ji  1,200| | Limit ₹2,000               |
                  Gupta ji ne 300 diye            >   | Gupta ji    800| |----------------------------|
 < Saved: Gupta ji ₹300 jama · baaki ₹500             | ...            | | Tarikh|Vivaran|Udhaar|Jama|Baaki|✓|
                                                      +----------------+ | ledger table, ruled style  |
                                                                         | Reversed rows struck through|
                                                                         | [WhatsApp log] [Reminders] |
                                                                         +---------------------------+
```
- **Baatcheet tab:** chat-style timeline grouped by day. Shopkeeper's raw text right-aligned in a `--surface-2` bubble with time; assistant result left-aligned, showing a compact summary of saved entries, undo/correction marks, and clarification Q&A. Filters: date range, customer, type (udhaar, payment, query, reminder). Search runs over raw text.
- **Customer khata tab:** left list (search, sorted by balance, reliability badge); right detail with header (name, masked number, language, balance, reliability badge, limit), then ledger table with columns Tarikh, Vivaran, Udhaar, Jama, Baaki and a verification column (✓, pending, ⚑). Reversed or corrected entries show struck through with a link to the replacement entry (audit trail). Below: three sub-tabs, which are the old pages folded in:
  - **WhatsApp** (the old `/phone`): the thread of confirmations, corrections, replies and reminders for this customer, with delivery status and the reason when undeliverable (`GET /api/phone/{customer_id}`). In mock mode a reply box labelled `Simulated phone: customer ka jawab` with quick chips `OK` and `Galat hai` posts to `POST /api/phone/{customer_id}/reply`. In real mode the thread is read-only (that route answers 409). A ⚑ in the ledger table opens this sub-tab.
  - **Reminders:** history (tone, due date, status, failure reason) from `GET /api/reminders?customer_id=` (§12.4, B-6). The statuses are shown as the backend reports them; while the worker still does not send through the WhatsApp outbox they read `queued`, and the UI must not invent a `sent`.
  - **Naam** (the old aliases panel on `/customers`): remembered spoken names with Add and Remove (`/api/customers/{id}/aliases`).
- The ledger table's Baaki column is the backend's `balance_after_paise` per row (§12.4, B-4), never summed in the browser.
- **Bahi-Khata theme:** ledger table gets the ruled-paper look and red margin line; in other themes it is a clean zebra table.
- **Empty state:** "Abhi koi record nahi. Khata page par pehla entry boliye."

## 7b. Screen 5: Settings
The old `/profile` page, restyled. One card, one Save button, toast "Settings save ho gayi".
- Read-only: email.
- Editable: owner name, shop name, **Sandesh ki bhasha** (the shop's message language: Hindi, Hinglish, Marathi, Gujarati), UPI ID, default credit limit (₹, integer rupees).
- Loads with `GET /api/auth/me`, saves with `PATCH /api/shop` (only changed fields; the limit is sent as `default_credit_limit_paise`).
- Theme and UI language are not here; they live in the sidebar footer and the header chip and are stored in cookies.

## 8. Shared components
- **Button:** primary (filled `--primary`), secondary (outlined), ghost. Min height 44px, visible focus ring: 2px `--primary` with a 2px offset (`--accent` fails 3:1 against the page background in Bahi-Khata and Haldi-Kesar).
- **Input / textarea:** 1px `--border`, focus ring `--primary`, error state `--danger` with message below.
- **Card:** `--surface`, `--border`, theme radius and shadow, 24px padding.
- **Stat card:** label (14px muted), number (40px, `--number-ink`), optional sub-label.
- **Badge:** reliability (backend values `reliable`, `watch`, `risky`, `new` map to `Reliable` green, `Watch` amber, `Risky` red, `Naya customer` neutral; no badge when the field is null), direction chips, verification chips. Never rely on color alone; always include text or an icon.
- **Verification icons:** ✓ verified, ● pending, ⚑ disputed.
- **Table:** sticky header, tabular numerals, right-aligned amounts.
- **Toast:** bottom-right, 4s, used for saved settings and undo confirmation.
- **Empty state:** small SVG, one sentence, one action.
- **Amount format:** `₹` with Indian grouping (₹1,23,456), integer rupees unless paise exist.

## 9. Languages
UI language follows the shop setting. Fixed strings live in translation files; keys are the same across all four.

| Key | Hinglish | Hindi | Marathi | Gujarati |
|---|---|---|---|---|
| nav.dashboard | Dashboard | डैशबोर्ड | डॅशबोर्ड | ડેશબોર્ડ |
| nav.khata | Khata (boliye) | खाता (बोलिए) | खाते (बोला) | ખાતું (બોલો) |
| nav.records | Purane Records | पुराने रिकॉर्ड | जुने रेकॉर्ड | જૂના રેકોર્ડ |
| nav.settings | Settings | सेटिंग्स | सेटिंग्ज | સેટિંગ્સ |
| cta.speak | Boliye: naya entry likhein | बोलिए: नई एंट्री लिखें | बोला: नवी एंट्री लिहा | બોલો: નવી એન્ટ્રી લખો |
| cta.submit | Likhein | लिखें | लिहा | લખો |
| cta.undo | Undo | वापस लें | मागे घ्या | પાછું લો |
| input.help | Kaise use karein | कैसे इस्तेमाल करें | कसे वापरायचे | કેવી રીતે વાપરવું |

UI language = the cookie `vk_ui_lang`, defaulting to the shop's `preferred_language` at login (the header chip changes only the cookie). Only the 8 keys above are specified; the agent adds the rest to the same translation files, with the same keys in all four languages, and marks them as drafts until a native speaker reviews them (tracker B4). Backend replies arrive already translated in `reply_text`; the UI never translates them.

Wordmark and tagline stay in Hindi/English in every language. Fonts must render Devanagari and Gujarati without missing glyphs.

## 10. Interaction and accessibility
- **Shortcut guard:** the `G` then `K` / `D` / `R` sequences are ignored while focus is in an input, textarea, select or contenteditable, and when Ctrl, Alt or Meta is held, so typing "Gupta ji ke…" never navigates. A sequence times out after 1 s.
- Keyboard: `Enter` submit, `Shift+Enter` newline, `Esc` clear, `G K` go to Khata, `G D` dashboard, `G R` records. Visible focus on every control.
- Motion is minimal: 150ms fades, no auto-playing animation.
- Color contrast at least 4.5:1 for text; icons plus text for states.
- Never block the UI for network calls; show the loading card.
- Text from the shopkeeper is rendered as plain text (escape everything).

## 11. Implementation notes for Claude Code
- Tokens in `web/styles/themes.css` as CSS variables under `html[data-theme]`. Components read only tokens, never raw hex.
- Use `next/font` with local files or `@fontsource` packages (Mukta, Poppins, Hind, Noto Sans Devanagari, Noto Sans Gujarati) copied at build time.
- Icons: `lucide-react`. Charts: a bundled library or inline SVG.
- Build the shell and tokens first, then screens in this order: Sign in/up, Khata, Dashboard, Purane Records. Each screen must render with seed data and in mock mode.
- Wire screens through the API in §12. Where §12.4 lists a backend addition, build it first, in its own PR; no UI-side business logic or totals.
- **Prerequisite for any new npm package** (`lucide-react`, the `@fontsource/*` packages): the web Dockerfile runs `npm ci`, so `package.json` and `package-lock.json` must change together. Someone on a machine that can run npm adds the packages and commits the lockfile before the UI PRs; otherwise `docker compose up` fails. Do not use `next/font/google` (it fetches at build time).
- If any requirement here conflicts with `AGENTS.md` rules (Docker, mock mode, tenant isolation), `AGENTS.md` wins.

## 12. Connection to the backend

### 12.1 Rules for every call
- **One origin.** The browser calls only `/api/*` on the web origin. The Next route handler `web/app/api/[...path]/route.ts` forwards to `API_INTERNAL_URL` (read at request time; set in compose). No other host, no CDN, no CORS.
- **Session.** Login and signup set the HttpOnly cookie `vk_session`; JavaScript never reads it. The shop comes from that cookie on the server: **the UI never sends a shop id**, and no URL contains one.
- **Writes** are `Content-Type: application/json`, even an empty `{}` (undo, reverse). The mic upload is the one exception: a raw `audio/*` body with the header `X-VK-Request: 1`.
- **401** anywhere clears local state and goes to Sign in.
- **Errors** have two shapes: `{detail}` (auth, customers, entries, shop) and `{error_code, message}` (turn routes; `message` is already in the shop's language, show it as is). 422 field errors show inline.
- **Money** is integer `*_paise`, shown with `formatINR` (`web/lib/money.ts`). The UI never adds, subtracts, averages or runs a balance. Signed values (`effect_paise`, `balance_paise`) come from the backend.
- **Dates:** the backend sends UTC timestamps and ready-made IST strings (`day_display`, "28 Nov, Sat"). Timestamps are formatted in `Asia/Kolkata`.
- **Types** mirror the backend schemas in `web/lib/api.ts`. Clients ignore unknown fields and unknown card types (the card compatibility rule in `docs/contracts/turn.md`); they still show `reply_text`.
- **Never block, never fake.** Show the loading card. A saved card appears only after the server answers (no optimistic ledger writes).
- **No websockets or SSE.** The only polling is the WhatsApp chip refresh (every 10 s for at most 2 min, while the tab is visible and the state is not final).

### 12.2 Existing endpoints by screen
| Screen | Purpose | Call | Notes |
|---|---|---|---|
| Sign in | log in | `POST /api/auth/login` `{email, password}` | 401 shows the inline error |
| Sign up | create the shop | `POST /api/auth/signup` `{email, password, shop_name, owner_name, preferred_language}` | 409 means the email exists: back to step 1 with an inline error |
| Sign up, step 2 extras | UPI ID, default limit | `PATCH /api/shop` `{upi_id?, default_credit_limit_paise?}` | Right after signup. If it fails the account still exists: go to the Dashboard and toast "Settings mein dobara try karein" |
| Shell | greeting, shop name, session check | `GET /api/auth/me` | Every page load |
| Shell | log out | `POST /api/auth/logout` `{}` | 204 |
| Shell, Status page | integration state, webhook URLs | `GET /api/status` | `integrations.{llm,stt,whatsapp}.mode`; mic enabled when `stt.mode` is `real` |
| Khata | submit text | `POST /api/turn` `{text}` | 1 to 500 characters, else 422 `{error_code, message}` |
| Khata | mic | `POST /api/turn/audio` | `audio/*`, at most 2 MB, header `X-VK-Request: 1`; returns `{transcript, reply}`; 409 when STT is mock |
| Khata | Undo | `POST <card.undo.path>` `{}` | Returns the reversal and the new balance |
| Khata | refresh a card's WhatsApp chip | `GET /api/entries/{entry_id}` | `confirmation`, plus `whatsapp_status` (B-4) |
| Dashboard | disputes | `GET /api/alerts?limit=20` | |
| Records, customer list | list with balance, limit, over-limit | `GET /api/customers/summary` | `reliability` added by B-2 |
| Records, customer header | name, area, language, number | `GET /api/customers/{id}` | The number is masked for display only |
| Records, ledger table | rows and open udhaar | `GET /api/entries?customer_id=…`, `GET /api/customers/{id}/balance` | Per-row Baaki: B-4 |
| Records, WhatsApp | thread, simulated reply | `GET /api/phone/{customer_id}`, `POST /api/phone/{customer_id}/reply` `{body}` | Reply answers 409 when WhatsApp is real |
| Records, Naam | aliases | `GET/POST /api/customers/{id}/aliases`, `DELETE /api/customers/{id}/aliases/{alias_id}` | |
| Settings | read, save | `GET /api/auth/me`, `PATCH /api/shop` | |

### 12.3 Khata: what the reply means
`POST /api/turn` returns `TurnReply {turn_id, input_text, source, reply_text, reply_language, status, cards[]}`. `reply_text` is always the card's lead sentence.

| Reply | Khata state (§6) |
|---|---|
| request in flight | Loading card |
| `status: ok` + one or more `entry_saved` | Saved entry card, one per entry, stacked |
| `entry_reversed` | "Wapas le liya" card (the reversed entry, and the replacement for a correction) |
| `customer_created` | "Naya customer jod diya" card |
| `balance` | Query answer card; the badge comes from `reliability.badge`, hidden when null |
| `customer_list` | List card (top owed, overdue or recently paid) |
| `daily_summary` | Summary card |
| `status: clarify` | Clarification card: `reply_text` is the question, chips from the `clarification` card (B-8) |
| `status: stub` | Info card with `reply_text` ("abhi supported nahi"); never shown as a success |
| `status: error`, or HTTP 4xx/5xx | Error card; the original text stays in the box |
| a card type the UI does not know | Skipped; `reply_text` still shows |

### 12.4 Backend additions the design needs
Today there is no endpoint for the Dashboard numbers, the conversation history, reminders or the per-row balance, and a few cards lack fields. These are required additions, built **before** the screens, in their own PR. Rules for all of them: shop-scoped (`TenantDb`, `ShopScoped` tables), integer paise, computed in Python from `settle()`, `reports.py` and the reliability service (never the LLM, never the browser), new fields default to `null` or empty so old clients keep working, each documented in `docs/contracts/ui_api.md`, each with tests and a row in the isolation harness. Tests are written, not run on the dev machine.

| # | Addition | Shape and source |
|---|---|---|
| B-1 | `GET /api/dashboard` | `{as_of, total_outstanding_paise, collected_today_paise, overdue_paise, overdue_count, risky_count, today_entry_count, remind_today[{customer_id, customer_name, customer_area, amount_paise, days_late, reliability}], series_30d[{day, udhaar_paise, payment_paise}], activity[8 × {entry_id, customer_id, customer_name, kind, amount_paise, created_at, confirmation, whatsapp_status}]}`. From `reports.py` (07) plus a new daily series function and the reliability service (10). |
| B-2 | `reliability` on each `GET /api/customers/summary` row | `{badge: reliable\|watch\|risky\|new, score: int\|null}` or null. |
| B-3 | Filters and names on `GET /api/entries` | Query: `date_from`, `date_to` (IST dates, inclusive), `kind`, `offset`. `EntryOut` gains `customer_name`, `customer_area`. |
| B-4 | Per-entry fields on `EntryOut` | `balance_after_paise` (only when `customer_id` is given; replayed by code with `settle()`), `whatsapp_status` (`queued\|sent\|delivered\|undeliverable\|failed\|null`, the latest confirmation or correction for that entry), `whatsapp_reason`. |
| B-5 | Conversation log and `GET /api/turns` | New append-only, shop-scoped `turns` table (next free migration, `0009`): one row per message received (`turn_id`, `source`, `input_text`, `reply_text`, `reply_language`, `status`, `intent`, `customer_id`, `entry_ids`, `created_at`), written for **every** turn including queries, clarifications and errors (today only writing turns commit, so the engine must commit the log row separately). Query: `customer_id`, `type` (`udhaar\|payment\|query\|reminder\|undo\|other`), `q` (text search), `date_from`, `date_to`, `limit`, `before`. The text is the shopkeeper's own words, never logged. History starts when this ships; old turns can't be recovered. |
| B-6 | `GET /api/reminders` | Read-only list from the 09 table: `{id, customer_id, entry_id, tone, status, due_date, sent_at, failure_reason}`; filter `customer_id`, `limit`. |
| B-7 | `demo_accounts` on `GET /api/status` | `[{label, email, password}]`, empty unless `SEED_DEMO` is on. |
| B-8 | `clarification` card on `TurnReply` | `{type: "clarification", kind, options[{position, label, area}]}`; options only for a "which customer?" question, empty otherwise. |
| B-9 | `limit_warning` on the `entry_saved` card | `{limit_paise, balance_paise}` or null, set by `credit_check` (10) when the new balance is over the limit. |

Check at build time: whether `balance` cards already carry `reliability` now that feature 10 is merged (its SPEC row says they do); the UI relies on it.

### 12.5 Order of work
1. Backend additions B-1 to B-9 (one PR, plus the `0009` migration).
2. npm packages and lockfile (a machine that can run npm).
3. Shell, tokens, themes, fonts, Sign in/up.
4. Khata, then Dashboard, then Purane Records and Settings.

## 13. Design Definition of Done
- [ ] All four screens implemented in all three themes; theme switch persists via cookie and needs no reload.
- [ ] No horizontal scroll at 1366×768 and 1920×1080.
- [ ] Devanagari and Gujarati text render correctly on every screen.
- [ ] Sign up creates a working shop from email, password, owner name and shop name, and lands on the Dashboard.
- [ ] Khata screen shows all result states in §6 (verifiable with mock mode).
- [ ] Every screen reads and writes only through the endpoints in §12; the UI sends no shop id and does no arithmetic.
- [ ] Backend additions B-1 to B-9 exist with tests and isolation-harness rows (cross-shop reads return nothing).
- [ ] `/phone`, `/customers` and `/profile` redirect to their new homes; the mock WhatsApp demo (reply "OK" / "Galat hai") still works from Purane Records.
- [ ] No `NEXT_PUBLIC_` variable is needed at runtime; `WISPR_HOTKEY_LABEL` is in `.env.example` and compose.
- [ ] Contrast table in §2 re-checked in a browser for all three themes.
- [ ] `package.json` and `package-lock.json` agree (committed from a machine that can run npm).
- [ ] Fonts and icons load with no internet access.
- [ ] `docker compose up` from a clean clone still works.
- [ ] Implementation Status in `SPEC.md` updated, including "UI" notes per feature.

### UI status (agent keeps current)
Written blind on 2026-11-30 (feature 14 branch): nothing was started, built, typechecked, linted or opened in a browser. `partial` means the code and tests exist; no row is `done` until someone runs them.

| Screen | Bahi-Khata | Haldi-Kesar | Neel-Mehendi |
|---|---|---|---|
| Sign in / Sign up | partial (written, not run) | partial (written, not run) | partial (written, not run) |
| Dashboard | partial (written, not run) | partial (written, not run) | partial (written, not run) |
| Khata | partial (written, not run) | partial (written, not run) | partial (written, not run) |
| Purane Records | partial (written, not run) | partial (written, not run) | partial (written, not run) |
| Settings | partial (written, not run) | partial (written, not run) | partial (written, not run) |

Known gaps in the UI:
- **Fonts are not bundled.** Mukta, Poppins and Hind are only named first in the `font-family` stacks, then Noto Sans Devanagari / Gujarati, then `system-ui`. "Fonts load with no internet access" is **not met**. No npm package was added (the lockfile cannot be regenerated on the dev machine), so `lucide-react` was replaced by inline SVG icons and the chart is inline SVG.
- **Contrast figures are calculated, not measured**; no browser check yet.
- **Theme cookie.** `vk_theme` is applied by an inline script in the root layout before first paint, not by `cookies()` in the layout: with `cacheComponents` on, reading cookies in the root layout blocks every route (Next docs, "Preventing flash before hydration").
- **Wispr label** is served by the web route `/ui-config` (read per request), not by a server-rendered prop, for the same reason.
- **Translations** beyond the 8 keys of section 9 are drafts, unreviewed (tracker B4).
- Records, Baatcheet: a reply shows `reply_text` and the status only (the turns log stores no card data). The `before` cursor is a turns row `id`.
- Only turns through `run_turn` are logged (the WhatsApp inbound webhook and the simulated phone are not).
- A static, hand-built preview is in `docs/ui-preview/index.html`; it can drift from the app.

### Backend additions status (agent keeps current)
Written blind, tests written, **none run** on the dev machine. Migration `0009` is new and un-run on Postgres.

| B-1 dashboard | B-2 reliability on summary | B-3 entry filters and names | B-4 per-entry fields | B-5 turns log | B-6 reminders list | B-7 demo accounts | B-8 clarification card | B-9 limit warning |
|---|---|---|---|---|---|---|---|---|
| partial (not run) | partial (not run) | partial (not run) | partial (not run) | partial (not run) | partial (not run) | partial (not run) | partial (not run) | partial (not run) |

## 14. Decisions and open items (2026-11-30)
Decided by the product owner:
- This file absorbs the review findings (fixed colour tokens, light wordmark on the band, shortcut guard, runtime Wispr label, demo quick-fill from the backend).
- New read endpoints and fields are specified in §12.4 and built first.
- `/phone`, `/customers` and `/profile` are folded into the screens, not kept as separate pages.
- The header language chip changes the UI language only.

Still open (owner needed):
- Who adds the npm packages and the lockfile (§11)?
- UI translations beyond the 8 keys are drafts until a native speaker reviews them (tracker B4).
- Where this work sits in `SPEC.md` §9 and `docs/PROGRESS.md` (it is not a numbered feature yet; feature 13 overlaps with the UI translation files).
- Built blind on 2026-11-30 (feature 14 branch): none of this has been run, typechecked or checked in a browser. The contrast figures are calculated, not measured on screen.
