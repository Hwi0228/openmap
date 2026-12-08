# GitHub Pages frontend

GitHub Pages serves the **upstream OpenStreetMap iD editor**. The deployment workflow checks out the pinned upstream release, builds it with its own build scripts, and publishes its original HTML, CSS, JavaScript, and assets.

There is intentionally no OpenMap-authored frontend UI here. Do not add a React/MapLibre viewer, custom toolbars, panels, icons, or styling.

The workflow uses these GitHub Actions variables when configured:

- `OPENMAP_OAUTH_URL`: OpenMap website origin used for OAuth.
- `OPENMAP_API_URL`: OpenMap API v0.6 base URL.
- `OPENMAP_OAUTH_CLIENT_ID`: OAuth client ID registered for iD.

Until all three are configured, the build points iD at the reserved `.invalid` domain. This is deliberate: iD must not silently use the public OpenStreetMap API. The editor becomes usable only after the OpenMap Rails application and OAuth client are deployed and these variables are set.

The deployed upstream version is pinned to the `v2.42.3` release tag in the Pages workflow. The workflow is the only frontend build definition; this directory intentionally contains no local UI implementation.
