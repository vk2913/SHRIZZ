# SHRIZZ — Public & Mac Universal 320K Song Fetcher

**SHRIZZ** is a universal 320 kbps CBR MP3 song fetcher with **OKLCH perceptual dark UI**, coupled **CRTWarp + musical NeonGlyphs** WebGL2 shaders, **Mac-wide duplicate protection**, **drag-and-drop tracklist import**, **QR code sharing**, a native **macOS Menu-Bar `SHRIZZ.app`**, and **Public Cloud Mode** (`SONGAPP_PUBLIC=1`) with per-visitor session isolation and rate limiting.

## Features
- **Universal Link Support:** YouTube, YouTube Music, Spotify, Instagram Reels/Posts, Apple Music, Tidal, Amazon Music, Deezer, JioSaavn, SoundCloud, Bandcamp, Google Share links (`share.google`), short links (`tinyurl`, `bit.ly`), and 1,000+ `yt-dlp` sites.
- **Duplicate Guard + Instant Play/Reveal:** Blocks duplicates within your batch and across your Mac (`~/.shrizz/index.db` + `~/Music` + macOS Spotlight), with 1-click **Play** and **Finder** reveal right on duplicate rows.
- **Drag-and-Drop Import:** Drop `.txt`, `.m3u`, `.m3u8`, or `.csv` files directly onto the Download card.
- **QR Share Modal:** Header **Share** button generates an offline SVG QR code for instant phone scanning.
- **Public Cloud Mode (`SONGAPP_PUBLIC=1`):** Isolated per-visitor sessions (`shrizz_sid` signed `HttpOnly` cookie), direct browser MP3/Zip downloads, 30-minute TTL auto-cleanup, per-IP rate limiting, and zero host-filesystem exposure.

## Run Locally on Mac
1. Double-click `install.command` once (or run `./build-app.command` to create `SHRIZZ.app`).
2. Double-click `SHRIZZ.app` (Menu-Bar app) or `start.command`.
3. Double-click `share-online.command` for a temporary public `tinyurl.com` link.
4. To AirDrop SHRIZZ to another Mac, double-click `package-airdrop.command` and AirDrop `SHRIZZ-AirDrop.zip` (never AirDrop the 164 MB `venv/` folder).

## Deploy Publicly (Docker / Render / Fly.io)
```bash
docker build -t shrizz .
docker run -p 8765:8765 -e SONGAPP_PUBLIC=1 shrizz
```
Or deploy directly with the included `render.yaml` (Render) or `fly.toml` (Fly.io).

## Tests
```bash
./venv/bin/python3 -m unittest discover -s tests -t . -v
```
