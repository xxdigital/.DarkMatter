# Dark Matter for Kodi 21

Source repository for the **Dark Matter** Kodi skin and its companion **Dark Matter Helper** add-on.

## Components

| Add-on | Folder | Version in uploaded source |
|---|---|---:|
| Dark Matter skin | `skin.darkmatter/` | `0.9.161` |
| Dark Matter Helper | `script.darkmatter.helper/` | `0.6.1` |

The skin is designed for Kodi 21 (Omega). The helper add-on provides the custom menu and widget management tools used by the skin.

## Install from ZIP

1. Download or build the ZIP for the add-on you want from its folder.
2. In Kodi, enable **Unknown sources** if needed.
3. Open **Add-ons → Install from zip file** and select the add-on ZIP.
4. Install the Helper add-on as well as the skin if Kodi does not install it automatically.
5. Select **Dark Matter** under **Settings → Interface → Skin**.

See `skin.darkmatter/README.md` and `skin.darkmatter/DARK_MATTER_HELPER_INSTALL.txt` for the component-specific notes.

## Browse downloads from Kodi File Manager

The GitHub Pages workflow publishes the add-on ZIPs with a browsable index at:

`https://xxdigital.github.io/.DarkMatter/kodi-source/`

After the workflow deploys, add that URL as a source in Kodi's File Manager. Then open **Add-ons → Install from zip file** and select the skin or Helper ZIP. The first deployment runs after this change reaches `main`; GitHub Pages must use **GitHub Actions** as its build and deployment source.

## Development notes

- Keep the two add-ons in their own folders; each folder is an independently packaged Kodi add-on.
- Preserve existing upstream attribution and license files when changing or redistributing the skin.
- Update the add-on version in the relevant `addon.xml` when preparing a release.
- Test changes in Kodi before describing a build as tested. The skin's own README contains the project's testing note and changelog references.

## Attribution and licensing

The skin's existing `LICENSE.txt` identifies Estuary, its contributors, and the applicable artwork and code licenses. Review and retain all upstream notices and comply with the applicable CC BY-SA 4.0 and GPL-2.0 terms when modifying or redistributing the skin. The Helper add-on's `addon.xml` declares GPL-2.0. This repository does not replace or override those component-level license terms.

## Current source snapshot

This repository starter was assembled from the two ZIP archives supplied for the project:

- `skin_darkmatter-0_9_161.zip`
- `script_darkmatter_helper-0_6_1.zip`

The original add-on ZIPs are retained and published for Kodi downloads.
