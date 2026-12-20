Dark Matter Helper 0.2.1

Optional companion script add-on for the Dark Matter Kodi skin.
Provides a browse-and-save picker for enabled video and music add-ons. The
selected plugin:// destination is stored in the chosen Dark Matter bottom-bar
slot. Program add-ons are selected and launched directly.

Install through Kodi: Add-ons > Install from zip file.
Requires Kodi's xbmc.python 3.0.1 API (Kodi 21.x).

0.1.1 fix: Files.GetDirectory no longer requests file/filetype as optional properties; Kodi supplies these fields automatically.

0.1.2 visual polish:
- Clearer browser heading and current-location breadcrumb.
- Distinct cyan folder labels, neutral item labels, and explicit back/use-section actions.
- Add-on browsing, selection order, JSON-RPC requests, and bottom-bar save keys are unchanged.


0.2.0 Widget Manager foundation:
- Create, rename, edit, enable/disable, reorder, assign, and remove widget definitions.
- Widget definitions are stored in the add-on profile as JSON and are not mixed with bottom-bar settings.
- Supports Kodi library sources and browsed video/music add-on plugin:// destinations.
- This release stores and manages definitions; home-screen rendering/migration is a separate skin integration phase.


0.2.1 command routing and diagnostics:
- Logs the installed Helper version and received command at startup.
- Accepts widgets, widget, and manager as Widget Manager command aliases.
- Tolerates a wrapper that includes default.py in the argument list.
- Existing choose,video/music/program bottom-bar picker behavior is preserved.


0.3.0 Custom Menu Manager foundation:
- Adds a separate menus.json store, independent from widgets.json and bottom-bar settings.
- Adds create, rename, action editing, icon editing, enable/disable, reorder, and remove operations.
- Accepts RunScript(script.darkmatter.helper,menus) to open the Custom Menu Manager.
- Existing Skin Shortcuts-generated Home menu remains untouched. Home-screen rendering and migration are not yet enabled in this release.

0.3.1 Fix: added missing "import re" (menu creation failed with name re is not defined); fixed literal \n showing in dialogs.

0.3.2 Custom Menu Manager: pick the destination from lists (video/music add-ons with folder browsing, program add-ons, Kodi library) instead of typing a path; manual entry kept as last option. Menu name defaults to the picked item.

0.3.3 Menu destination picker: browse ANY add-on (video, music, pictures, program) with category/section picking (Open vs Use this category), plus a Kodi functions list (settings, favourites, PVR, power menu, library update, etc.).

0.4.0 Main menu support: each menu is MAIN (Home carousel) or BAR (bottom bar); "Seed main menu with defaults"; move between bars; per-item background image. Widgets assigned to a menu (ID or name) feed that carousel item.

0.5.0 Widget Manager like the menu manager: browse any add-on and pick a category, Kodi library list (more sources), widget shape (landscape/poster/square/small), show-under picker from your main menu items, max 8 per item, per-menu widget list from each menu (Manage widgets for this menu). Fixes the menu editor so Move/Background/Done work (Done was exiting on Move).

0.6.0 Menu tags: optional small tag per main menu item (e.g. STREAM, LIBRARY) shown on the pill tile and above the big title. Set when adding a menu or in the menu editor (Set tag). Seeded defaults are tagged.
