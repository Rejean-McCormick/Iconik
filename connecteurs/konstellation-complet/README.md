# Iconik → Konstellation Full

The integrated public Kristals reader (`/kristals-publics/index.html`) uses the same symbol catalog as Konstellation Light. No additional project or Replicate call is required. The `iconik.assets/1.0` manifest includes only images approved at export time.

## Local installation (Windows)

1. In Iconik, open **Konstellation · Light + Full**, approve images and export the ZIP. Extract into a dedicated local directory, e.g. `C:\mycode\Iconik\exports\konstellation`. Use the same directory for both readers. Replace the complete directory with each new export; do not merge old files.
2. From Iconik, check the patch: `py -3 connecteurs\konstellation-complet\appliquer.py C:\mycode\Konstellation`.
3. Install only after the check passes: `py -3 connecteurs\konstellation-complet\appliquer.py C:\mycode\Konstellation --apply`.
4. Start Konstellation from CMD with the export path:

```bat
set "KONSTELLATION_ICONIK_SYMBOLS=C:\mycode\Iconik\exports\konstellation"
cd /d C:\mycode\Konstellation
call Konstellation.cmd
```

The regular launcher rebuilds Astro assets. Open the public Kristals reader; a 96 px symbol (64 px on mobile) appears next to the title. Refresh after replacing the export directory. Previously extracted ZIPs remain unchanged after approval revocation until replaced.

## Scope and safety

- Explicit local-profile activation on loopback. No remote image download, canonical source changes or automatic publishing.
- The server adds image descriptors to the verified public catalog without changing bundles or hashes. `slug`, `source_ref` and `surface_digest` must match. Mismatched revisions are ignored. WebP bytes, size and SHA-256 are checked before advertising and serving.
- Missing or invalid manifest: standard rendering without symbols. Missing or modified image: ignored and HTTP 404 at its URL. Unapproved files are not served.
- Private collection views, Astrolabe, isolated v11 views and permissions remain unchanged. This integration covers public Kristals only.
- The public index and remote bundles remain necessary; the local sidecar does not enable offline reading.
- The patch checks the 26 November 2026 snapshot hashes, rejects differing files and backs up originals. To roll back, restore backups, remove only new files in `created-files.json`, and rebuild.

## Recorded verification

On a snapshot copy, the original connector documentation reports `node --check server/index.mjs`, `node --check public/kristals-publics/app.js`, and 10 passing tests from `node --test tests/iconik-symbols.test.mjs tests/public-kristals-connector.test.mjs tests/public-kristals-connector-ui.test.mjs`. These used test catalogs and images, not real remote calls. Astro build and full browser rendering under Node 24.15+ remain to be verified in the actual installation.
