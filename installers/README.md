# Native installers

Run **Native installers** manually to test without publishing. A push of a
`vMAJOR.MINOR.PATCH` tag creates a release only after all three jobs pass.
Builds are unsigned: no signing identities or private keys are required.
Use only trusted builds. Chrome, microphone permissions and a Toingg account
are still needed for normal voice use. The offline check needs none of them.

- Windows x64: run the per-user setup and launch Toingg Jarvis from Start.
- Debian/Ubuntu amd64 (glibc 2.35+): `sudo apt install ./Jarvis-*.deb`, then
  run `toingg-jarvis` or use the desktop entry.
- macOS: extract the ZIP for the matching runner architecture and move
  Jarvis.app to Applications. It opens Terminal for interactive setup.
  Gatekeeper may block unsigned builds.

Installed settings live under `ToinggJarvis/config.json` in LocalAppData,
Library/Application Support or the XDG config directory (default `~/.config`).
Source launches continue using the checkout. Never distribute `config.json`.

Run `python -m unittest test_package` from the repository root. In CI, the
installed executable (on macOS, `Jarvis.app/Contents/MacOS/start`) is run with
`--check-package` from outside the checkout. It checks both HTML files, the
sample and a temporary settings round trip, not microphone or network access.
