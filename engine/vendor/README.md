# Runtime timer dependency

## Phaser

`phaser.min.js` is the unmodified Phaser 3.80.1 browser build (MIT license,
https://phaser.io). It is vendored here so the game boots on a phone that has
no route to a public CDN: `index.html` loads the local copy first and only
falls back to jsdelivr when the vendored file is missing.

SHA256 of the vendored file: `62081f6a1b51d040473f919ffedef9009953c20833518e146da5a8d1c9405ea8`
(identical to the `phaser@3.80.1` package on npm).

To refresh it, download `phaser.min.js` from the npm package of the same
version, check the SHA256 against the one above, and replace the file in place.

## Fonts

`fonts/` holds the **Press Start 2P** pixel font (latin and latin-ext subsets,
OFL-1.1, Copyright 2012 The Press Start 2P Project Authors). The license text
is `fonts/OFL.txt`. It is vendored so the HUD keeps its look on a phone whose
network cannot reach Google Fonts; `index.html` declares the local `@font-face`
and no longer links the remote stylesheet.

To refresh it, download the two subsets from the `pressstart2p` family of the
Google Fonts repository and replace the files in place.

`fake-timers.js` bundles [@sinonjs/fake-timers](https://github.com/sinonjs/fake-timers) 15.4.0, @sinonjs/commons 3.0.1 and type-detect 4.0.8 with esbuild 0.28.0. The unmodified upstream code and license notices are retained; full dependency licenses are in `fake-timers.LICENSE.txt`.

The runtime host injects this local bundle before game code and uses the public `install` and `tickAsync` APIs. Advancing time does not register additional browser initialization scripts. Exported games do not load it. End users need neither npm nor network access to obtain the bundle.

To rebuild from the source repo, run `uv run python src/engine/vendor/build.py`. Only this developer rebuild requires Node.js/npm. All build dependencies and npm cache stay in the project's `.cache/`. The browser build leaves Node's `util` external because upstream accesses it only when a Node process global exists; the bundle runs in a fresh browser page before game code.
