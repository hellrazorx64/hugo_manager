# Hugo Manager for Frappe

Manage **Hugo** static websites, folders, publications, themes, fonts, color schemes, live previews, and multi-site Cloudflare deployments **100% from the Frappe Desk GUI** — with zero loose files to touch.

---

## Core Architecture (DocTypes)

- **`Hugo Site`** — Site configuration (`hugo.toml`), logo (`SVG/PNG`), hero/owner photo, multilingual setup, global font defaults, Primary/Secondary/Tertiary color scheme, and inline editable **Text Blocks** (`data/blocks.json`).
- **`Hugo Folder`** *(Tree DocType)* — Nested content sections (`_index.md`) with **Text Alignment** (`Left`, `Right`, `Centered`, `Justified`) and automatic top-bar navigation ordering (`Weight`).
- **`Hugo Publication`** — Page bundles (`index.md` + bundled images) with structured frontmatter, auto-slugs, SEO health score, scheduled publishing, **Insert Shortcode** picker, and **Create Translation** workflow.
- **`Hugo Deployment`** — Upper-level multi-site composer that mounts multiple `Hugo Site`s at different paths (e.g. `/` and `/vpn`) into **one unified static repository** for **Cloudflare Workers (Static Assets)**, **Cloudflare Pages**, or **GitHub Pages**.
- **`Hugo Font`** — Global self-hosted font library (`.woff2`, `.woff`, `.ttf`, `.otf`) bundled into `fonts/` at build time (zero Google Fonts tracking).
- **`Hugo Build Log`** — Full audit trail of every Hugo build (duration, command, stdout, warnings/errors).

---

## Key Features

### 1. Live Preview & `DEV: ON` Inline Editor
- Every site is previewable directly inside Frappe at `/hugo-preview/<site-slug>` (served via `HugoPreviewRenderer` with true MIME types and zero trailing-slash redirect loops).
- Toggle **`DEV: ON`** (top-right floating button, preview-only — **never** included in production builds) to:
  - Click **any text element** on **any theme** to edit its text, **Font Override**, **Size (`pt`)**, or **Color Override** inline, or **Hide / Remove** it.
  - Click any `Hugo Publication` card to jump straight to its Frappe Desk form.

### 2. Typography & Color Scheme Inheritance
- **Cascade:** `Hugo Text Block` override → `Hugo Site` default → Theme default.
- **Fonts:** Upload `.woff2`/`.ttf`/`.otf` in `Hugo Font`, set **Default Heading/Body Font & Size (`pt`)** on `Hugo Site`, or override per block.
- **Colors:** Set **Primary**, **Secondary**, and **Tertiary** colors on `Hugo Site` (Tertiary is scoped to light mode so Dark Mode stays intact).
- **Inline Title Styling:** Use `*text*#color:teal`, `**text**#color:22c55e`, or `[text]#color:hex` in Site/Publication titles (auto-stripped for SEO `<title>` tags and slugs).

### 3. Multilingual Support
- Set **Languages (Multilingual)** on `Hugo Site` (e.g. `fr:Français, en:English, zh:中文`).
- Click **Create Translation** on any `Hugo Publication` to create a linked draft sharing the same `translation_key`.

### 4. Universal Action Button Shortcode (Links, Email & Iframe Modal)
Insert buttons anywhere in Markdown via **Insert Shortcode → Action Button** or manually:
```markdown
{{< button label="Écrire à info@menagetoi.ca →" href="mailto:info@menagetoi.ca" >}}
{{< button label="Voir Partenariat →" href="/partenariat" >}}
{{< button label="Réserver en ligne →" href="https://example.com" style="soft" >}}
{{< button label="Ouvrir dans une fenêtre →" href="/partenariat" mode="iframe" >}}
```
- Internal paths (`/partenariat`) automatically resolve **both** in `/hugo-preview/<site>/...` and on Cloudflare production.
- External URLs automatically open in a new tab with `rel="noopener noreferrer"`.
- `mode="iframe"` opens the target URL inside a responsive centered **Iframe Modal** (backdrop blur, `×` / `Esc` to close, `Ouvrir ↗` link) so visitors stay on the current page.

### 5. Multi-Site Cloudflare Deployment & Hardened Deploy Keys
- **Host Compatibility** selector on `Hugo Deployment`:
  - `Cloudflare Workers (Static Assets)` — outputs `public/` + `wrangler.jsonc` + `worker.js` (handling `/api/contact` → Cloudflare R2 `FORMS_BUCKET` + optional Turnstile).
  - `Cloudflare Pages` — outputs `public/` + `functions/api/contact.js`.
  - `GitHub Pages / Static Root` — outputs to repo root + `.nojekyll`.
- **ED25519 Deploy Key Generator (`-o -a 100`):**
  - Optional 256-bit auto-generated passphrase, with **one-time view / zero-knowledge mode** (never stored on server; prompted in-memory on push).
  - Private keys are encrypted at rest in Frappe `__Auth` and shredded with random bytes immediately after `git push`.
  - Supports multi-line custom **Commit Messages** on push and **Download Production ZIP**.

---

## Bundled Custom Themes (`hugo_manager/themes/`)
- **`menages-clean`** — Calm, breathing, confidence-inspiring theme with in-place expandable cards, uploadable owner portrait, dynamic folder navbar, Light/Dark mode, and `button` shortcode.
- **`boily-modern`** — Sharp architectural corporate theme (FR / EN / 中文 `i18n`, Light/Dark mode, hairline services matrix).
- **`geodesic-vpn`** — Dark-glass 3D rotating geodesic icosahedron theme with interactive Control Plane tabs.
- **`aetheria-kinetic`** — Avant-garde deep-tech theme with 60fps neural particle canvas, 3D holographic tilt cards, and live oscilloscope.
- **`scheduling`** — Minimal scheduling/booking theme.

---

## Installation
```bash
bench get-app https://github.com/hellrazorx64/hugo_manager
bench --site <your-site> install-app hugo_manager
bench --site <your-site> migrate
```
Ensure the `hugo` (Extended) binary is installed and its path is set on `Hugo Site` (defaults to `/home/frappe-user/.local/bin/hugo` or `PATH`).
