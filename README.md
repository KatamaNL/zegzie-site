# zegzie-site

Static support page and privacy policy for the iPhone and iPad app ZegZie, served by GitHub Pages
on `https://zegzie.nl/` (legacy build from `main` `/`; custom domain via `CNAME`; DNS in
Cloudflare, records via `cf_dns.py`).

- `index.html`: support page (intro, App Store link, FAQ and contact). The intro and FAQ are the
  text of `docs/app-store/support-nl.md` in `KatamaNL/spraak-naar-tekst-opa`, word for word; the
  only deviation is the bold status message item (`"Eén keer internet nodig".` with a full stop).
- `privacy/index.html`: privacy policy. The app links here (`PrivacyText.policyURL` in
  `KatamaNL/spraak-naar-tekst-opa`) and App Store Connect uses it as the Privacy URL.
- `404.html`: own not-found page (GitHub Pages serves it for every unknown path; absolute paths only).
- `robots.txt`, `sitemap.xml`: the two pages, equal to their canonicals.
- Source texts live in `docs/app-store/` of the app repo; keep both in sync and update the
  "Laatst bijgewerkt" date on every change of the privacy policy (not for `<head>` metadata).

No build step, no external fonts, no trackers, no scripts: the only `<script>` is the JSON-LD data
block (`MobileApplication`) on the home page.

## Checks

`python3 tests/check_site.py` (standard library only) checks titles, descriptions, canonicals, OG
tags, the Smart App Banner, links, the FAQ against the `support-nl.md` fixture, the JSON-LD,
`robots.txt`, `sitemap.xml` and the Pages config. It runs in CI (`.github/workflows/check.yml`) on
every pull request and push to `main`. When `support-nl.md` changes, update the fixture in the
script and the page together.
