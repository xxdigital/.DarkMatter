# -*- coding: utf-8 -*-
"""Dark Matter companion helper for Kodi 21.

Usage: RunScript(script.darkmatter.helper,choose,video,1)
       RunScript(script.darkmatter.helper,choose,music,2)
       RunScript(script.darkmatter.helper,choose,program,3)

The helper deliberately runs outside the skin's XML/Python process paths. It
uses Kodi JSON-RPC to inspect plugin directories and writes the final choice to
skin strings only after the user confirms it.
"""
import json
import re
import sys
import urllib.parse
import os
import uuid
import xbmcvfs

import xbmc
import xbmcaddon
import xbmcgui

ADDON = xbmcaddon.Addon()
ADDON_ID = ADDON.getAddonInfo('id')
DIALOG = xbmcgui.Dialog()


def log(message, level=xbmc.LOGINFO):
    xbmc.log('[%s] %s' % (ADDON_ID, message), level)


def json_rpc(method, params):
    request = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    response = xbmc.executeJSONRPC(json.dumps(request))
    try:
        data = json.loads(response)
    except Exception:
        raise RuntimeError('Kodi returned an unreadable response for %s' % method)
    if 'error' in data:
        raise RuntimeError(data['error'].get('message', 'Kodi JSON-RPC error'))
    return data.get('result', {})


def set_skin_string(name, value):
    # Skin.SetString with an explicit value avoids opening a keyboard dialog.
    # Commas and closing parentheses are encoded so Kodi's builtin parser does
    # not mistake characters inside plugin URLs for argument delimiters.
    value = str(value or '')
    value = value.replace(',', '%2C').replace(')', '%29')
    xbmc.executebuiltin('Skin.SetString(%s,%s)' % (name, value))


def get_addons(kind):
    types = {
        'video': 'xbmc.addon.video',
        'music': 'xbmc.addon.audio',
        'program': 'xbmc.addon.executable',
        'image': 'xbmc.addon.image',
    }
    result = json_rpc('Addons.GetAddons', {
        'type': types[kind],
        'enabled': True,
        'properties': ['name', 'thumbnail']
    })
    addons = result.get('addons', [])
    return sorted(addons, key=lambda item: (item.get('name') or item.get('addonid', '')).lower())


def get_directory(path, media):
    result = json_rpc('Files.GetDirectory', {
        'directory': path,
        'media': media,
        # Files.GetDirectory always returns the required `file` and
        # `filetype` fields in each List.Item.File. They are not selectable
        # List.Fields.Files properties, so requesting them here triggers
        # Kodi JSON-RPC -32602 (Invalid params).
        'properties': ['title', 'thumbnail', 'art', 'plot']
    })
    return result.get('files', [])


def choose_addon(kind, addons=None):
    addons = addons if addons is not None else get_addons(kind)
    if not addons:
        DIALOG.ok('Dark Matter', 'No enabled %s add-ons were found.' % kind)
        return None
    labels = []
    for addon in addons:
        name = addon.get('name') or addon.get('addonid')
        labels.append('%s  [%s]' % (name, addon.get('addonid', '')))
    index = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]ADD-ON BROWSER[/COLOR]\n[COLOR FF8C9AA7]Choose an installed %s add-on[/COLOR]' % kind, labels)
    if index < 0:
        return None
    return addons[index]


def is_directory(item):
    if item.get('filetype') == 'directory':
        return True
    path = item.get('file', '')
    return path.startswith('plugin://') and path.endswith('/')


MEDIA_FOR_KIND = {'video': 'video', 'music': 'music', 'image': 'pictures', 'program': 'files'}


def browse_plugin(addon, kind, pick_folders=False):
    addon_id = addon['addonid']
    media = MEDIA_FOR_KIND.get(kind, 'video')
    root = 'plugin://%s/' % addon_id
    addon_name = addon.get('name') or addon_id
    addon_icon = addon.get('thumbnail') or ''
    # Keep a breadcrumb stack so the saved slot label reflects the selected
    # section name even when an add-on uses query-string plugin URLs.
    stack = [(root, addon_name)]

    while stack:
        current, current_label = stack[-1]
        try:
            entries = get_directory(current, media)
        except Exception as exc:
            log('Directory read failed for %s: %s' % (current, exc), xbmc.LOGWARNING)
            DIALOG.ok('Dark Matter', 'Kodi could not read this add-on section.\n\n%s' % exc)
            return None

        folders = [entry for entry in entries if is_directory(entry)]
        files = [entry for entry in entries if not is_directory(entry)]
        display = ['[COLOR FF00D9FF]USE THIS SECTION[/COLOR]  [COLOR FFFFFFFF]%s[/COLOR]' % current_label]
        if len(stack) > 1:
            display.append('[COLOR FF8C9AA7]BACK TO PREVIOUS FOLDER[/COLOR]')
        for entry in folders:
            folder_name = entry.get('label') or entry.get('title') or entry.get('file', 'Folder')
            display.append('[COLOR FF00D9FF]FOLDER  ›[/COLOR]  [COLOR FFFFFFFF]%s[/COLOR]' % folder_name)
        for entry in files:
            item_name = entry.get('label') or entry.get('title') or entry.get('file', 'Item')
            display.append('[COLOR FF8C9AA7]ITEM[/COLOR]  [COLOR FFFFFFFF]%s[/COLOR]' % item_name)

        heading = '[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]%s[/COLOR]\n[COLOR FF8C9AA7]%s[/COLOR]' % (addon_name, current_label)
        index = DIALOG.select(heading, display)
        if index < 0:
            return None
        if index == 0:
            return {
                'path': current,
                'label': _clean_label(current_label),
                'icon': addon_icon,
                'addonid': addon_id,
                'type': kind,
            }
        offset = 1
        if len(stack) > 1:
            if index == 1:
                stack.pop()
                continue
            offset = 2
        folder_index = index - offset
        if folder_index < len(folders):
            selected = folders[folder_index]
            next_path = selected.get('file')
            if next_path:
                if not next_path.endswith('/') and '?' not in next_path:
                    next_path += '/'
                next_label = selected.get('label') or selected.get('title') or addon_name
                if pick_folders:
                    act = DIALOG.select(str(next_label), ['Open this category', 'Use this category as the menu item'])
                    if act < 0:
                        continue
                    if act == 1:
                        return {
                            'path': next_path,
                            'label': _clean_label(next_label),
                            'icon': selected.get('thumbnail') or addon_icon,
                            'addonid': addon_id,
                            'type': kind,
                        }
                stack.append((next_path, next_label))
            continue
        file_index = folder_index - len(folders)
        if 0 <= file_index < len(files):
            selected = files[file_index]
            selected_path = selected.get('file')
            if selected_path:
                selected_label = selected.get('label') or current_label
                confirm = DIALOG.yesno('Use this item?', selected_label)
                if confirm:
                    return {
                        'path': selected_path,
                        'label': _clean_label(selected_label),
                        'icon': selected.get('thumbnail') or addon_icon,
                        'addonid': addon_id,
                        'type': kind,
                    }
    return None


def _clean_label(value):
    value = str(value or 'Add-on').replace(',', ' ').replace(')', ' ')
    return value[:80]


def save_video_or_music(slot, choice):
    set_skin_string('DMBarPath%s' % slot, choice['path'])
    set_skin_string('DMBarCustomLabel%s' % slot, choice['label'])
    set_skin_string('DMBarCustomIcon%s' % slot, choice.get('icon', ''))
    set_skin_string('DMBarCustomType%s' % slot, choice['type'])
    set_skin_string('DMBar%s' % slot, 'custom_addon')
    DIALOG.notification('Dark Matter', 'Bottom bar updated: %s' % choice['label'], xbmcgui.NOTIFICATION_INFO, 2500)


def save_program(slot, addon):
    set_skin_string('DMBarAddon%s' % slot, addon['addonid'])
    set_skin_string('DMBar%s' % slot, 'program_addon')
    DIALOG.notification('Dark Matter', 'Bottom bar updated: %s' % (addon.get('name') or addon['addonid']), xbmcgui.NOTIFICATION_INFO, 2500)



# Widget Manager 0.2.0. Definitions are deliberately stored separately from
# Skin.String values used by the proven six-slot bottom bar.
WIDGET_SCHEMA = 1
LIBRARY_SOURCES = [
    ('Movies', 'video', 'videodb://movies/titles/'),
    ('TV Shows', 'video', 'videodb://tvshows/titles/'),
    ('Recently Added Movies', 'video', 'videodb://recentlyaddedmovies/'),
    ('Recently Added Episodes', 'video', 'videodb://recentlyaddedepisodes/'),
    ('Music Albums', 'music', 'musicdb://albums/'),
    ('Recently Added Albums', 'music', 'musicdb://recentlyaddedalbums/'),
    ('In Progress TV Shows', 'video', 'videodb://inprogresstvshows/'),
    ('Movie Sets', 'video', 'videodb://movies/sets/'),
    ('Music Artists', 'music', 'musicdb://artists/'),
    ('Recently Played Albums', 'music', 'musicdb://recentlyplayedalbums/'),
]


def _widget_store_path():
    profile = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
    if not xbmcvfs.exists(profile):
        xbmcvfs.mkdirs(profile)
    return os.path.join(profile, 'widgets.json')


def load_widgets():
    path = _widget_store_path()
    if not xbmcvfs.exists(path):
        return {'schema': WIDGET_SCHEMA, 'widgets': []}
    handle = xbmcvfs.File(path, 'r')
    try:
        raw = handle.read()
    finally:
        handle.close()
    data = json.loads(raw or '{}')
    if not isinstance(data, dict) or not isinstance(data.get('widgets'), list):
        raise RuntimeError('Widget data has an unsupported format. It was left untouched.')
    if data.get('schema', 1) > WIDGET_SCHEMA:
        raise RuntimeError('Widget data was created by a newer Helper version. Update Dark Matter Helper first.')
    clean = []
    for item in data['widgets']:
        if not isinstance(item, dict) or not item.get('id') or not item.get('source'):
            continue
        clean.append(item)
    data['widgets'] = clean
    data['schema'] = WIDGET_SCHEMA
    return data


def save_widgets(data):
    """Write widget data safely on Kodi's translated local profile path.

    xbmcvfs.rename() does not consistently replace an existing destination on
    Windows. The old implementation therefore allowed the first save but
    rejected every later edit. Use the local filesystem's atomic os.replace()
    for the translated profile path, with a rollback-safe backup fallback.
    """
    path = _widget_store_path()
    temp_path = path + '.tmp'
    backup_path = path + '.bak'
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)

    # Write and validate the temporary file before touching the current data.
    handle = xbmcvfs.File(temp_path, 'w')
    try:
        handle.write(payload)
    finally:
        handle.close()

    check = xbmcvfs.File(temp_path, 'r')
    try:
        written = check.read()
    finally:
        check.close()
    if written != payload:
        try:
            xbmcvfs.delete(temp_path)
        except Exception:
            pass
        raise RuntimeError('Temporary widget data could not be verified. Existing widget data was preserved.')

    # Preferred path: atomic replace, supported by Python 3 on Windows and
    # other local filesystems. The path is local because it was translated
    # from the add-on profile with xbmcvfs.translatePath().
    try:
        os.replace(temp_path, path)
        return
    except Exception as replace_error:
        log('Atomic widget replace failed, trying backup-safe fallback: %s' % replace_error, xbmc.LOGWARNING)

    # Fallback for unusual filesystems: move the current file aside, install
    # the complete temp file, and restore the original if installation fails.
    had_original = os.path.exists(path)
    try:
        if os.path.exists(backup_path):
            os.remove(backup_path)
        if had_original:
            os.rename(path, backup_path)
        os.rename(temp_path, path)
        if had_original and os.path.exists(backup_path):
            os.remove(backup_path)
    except Exception as exc:
        try:
            if os.path.exists(path) and os.path.exists(backup_path):
                os.remove(path)
            if had_original and os.path.exists(backup_path):
                os.rename(backup_path, path)
        except Exception as restore_error:
            log('CRITICAL: widget backup restore failed: %s' % restore_error, xbmc.LOGERROR)
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
        except Exception:
            pass
        raise RuntimeError('Could not safely save widgets.json (%s). Existing widget data was preserved where possible.' % exc)


WIDGET_SHAPES = [('landscape', 'Landscape (wide)'), ('poster', 'Poster (tall)'), ('square', 'Square'), ('mini', 'Small tiles')]
MAX_WIDGETS_PER_MENU = 8


def _main_menus():
    try:
        menus = load_menus()['menus']
    except Exception as exc:
        log('Could not load menus for widget assignment: %s' % exc, xbmc.LOGWARNING)
        return []
    main = [m for m in menus if m.get('bar') == 'main']
    return sorted(main, key=lambda m: m.get('order', 0))


def _menu_name(menu_ref):
    ref = str(menu_ref or '').strip().lower()
    if not ref:
        return 'Unassigned'
    for menu in _main_menus():
        if ref in (str(menu.get('id', '')).lower(), str(menu.get('name', '')).lower()):
            return menu.get('name', menu_ref)
    return str(menu_ref)


def _shape_name(value):
    return dict(WIDGET_SHAPES).get(str(value or 'landscape').lower(), 'Landscape (wide)').split(' (')[0]


def _widget_summary(widget):
    state = 'ON' if widget.get('enabled', True) else 'OFF'
    return '%s  [%s]  [%s]  %s' % (widget.get('name', 'Widget'), _menu_name(widget.get('menu')), _shape_name(widget.get('aspect')), state)


def _choose_widget_source():
    options = [
        'Browse any add-on (pick a category)',
        'Kodi library (Movies, TV, Music...)',
        'Type a path manually',
    ]
    choice = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]CHOOSE WIDGET SOURCE[/COLOR]', options)
    if choice < 0:
        return None
    if choice == 1:
        labels = [item[0] for item in LIBRARY_SOURCES]
        selected = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  KODI LIBRARY', labels)
        if selected < 0:
            return None
        label, kind, path = LIBRARY_SOURCES[selected]
        return {'source': path, 'source_label': label, 'source_type': 'library', 'media': kind, 'addonid': ''}
    if choice == 2:
        value = DIALOG.input('Widget path (plugin:// or library path)')
        if not value or not value.strip():
            return None
        kind = 'music' if value.strip().startswith('musicdb://') else 'video'
        return {'source': value.strip(), 'source_label': value.strip()[:60], 'source_type': 'manual', 'media': kind, 'addonid': ''}
    addon = _choose_any_addon()
    if not addon:
        return None
    kinds = addon.get('kinds', [])
    kind = kinds[0] if kinds else 'video'
    if len(kinds) > 1:
        picked = DIALOG.select('Use %s as' % (addon.get('name') or addon['addonid']), [dict(ADDON_TYPE_TO_KIND)[k] for k in kinds])
        if picked < 0:
            return None
        kind = kinds[picked]
    selected = browse_plugin(addon, kind, pick_folders=True)
    if not selected:
        return None
    return {
        'source': selected['path'],
        'source_label': selected['label'],
        'source_type': 'plugin',
        'media': kind,
        'addonid': selected.get('addonid', addon.get('addonid', '')),
    }


def _ask_menu(default=''):
    """Pick the main-menu item this widget belongs to, from a list."""
    menus = _main_menus()
    if not menus:
        DIALOG.ok('Widget Manager', 'There are no main menu items yet.\n\nOpen the Custom Menu Manager and use "Seed main menu with defaults" or add a MAIN menu first.')
        return None
    labels = [m.get('name', m.get('id')) for m in menus]
    preselect = -1
    ref = str(default or '').strip().lower()
    for i, m in enumerate(menus):
        if ref in (str(m.get('id', '')).lower(), str(m.get('name', '')).lower()):
            preselect = i
    index = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]SHOW THIS WIDGET UNDER[/COLOR]', labels, preselect=preselect)
    if index < 0:
        return None
    return menus[index].get('id') or menus[index].get('name')


def _ask_shape(default='landscape'):
    labels = [label for _key, label in WIDGET_SHAPES]
    keys = [key for key, _label in WIDGET_SHAPES]
    preselect = keys.index(default) if default in keys else 0
    index = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]WIDGET SHAPE[/COLOR]', labels, preselect=preselect)
    if index < 0:
        return None
    return keys[index]


def _count_for_menu(data, menu_ref, skip_id=None):
    name = _menu_name(menu_ref).lower()
    return len([w for w in data['widgets'] if w.get('id') != skip_id and _menu_name(w.get('menu')).lower() == name])


def _add_widget(data, menu_filter=None):
    source = _choose_widget_source()
    if not source:
        return
    name = DIALOG.input('Widget name', defaultt=source['source_label'][:60])
    if not name or not name.strip():
        return
    menu = menu_filter or _ask_menu('')
    if menu is None:
        return
    if _count_for_menu(data, menu) >= MAX_WIDGETS_PER_MENU:
        DIALOG.ok('Widget Manager', 'A menu item can show at most %d widgets.' % MAX_WIDGETS_PER_MENU)
        return
    shape = _ask_shape('landscape')
    if shape is None:
        return
    widget = {
        'id': uuid.uuid4().hex[:12],
        'name': name.strip()[:80],
        'menu': str(menu)[:80],
        'aspect': shape,
        'source': source['source'],
        'source_label': source['source_label'],
        'source_type': source['source_type'],
        'media': source['media'],
        'addonid': source.get('addonid', ''),
        'enabled': True,
        'order': len(data['widgets']),
    }
    data['widgets'].append(widget)
    save_widgets(data)
    DIALOG.notification('Dark Matter', 'Widget created: %s' % widget['name'], xbmcgui.NOTIFICATION_INFO, 2500)


def _edit_widget(data, widget):
    while True:
        menu = [
            'Rename: %s' % widget.get('name', ''),
            'Change source: %s' % widget.get('source_label', ''),
            'Show under: %s' % _menu_name(widget.get('menu')),
            'Shape: %s' % _shape_name(widget.get('aspect')),
            'Turn %s' % ('OFF' if widget.get('enabled', True) else 'ON'),
            'Move up',
            'Move down',
            'Remove widget',
            'Done',
        ]
        choice = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]EDIT WIDGET[/COLOR]\n%s' % widget.get('name', ''), menu)
        if choice < 0 or choice == 8:
            return
        if choice == 0:
            value = DIALOG.input('Widget name', defaultt=widget.get('name', ''))
            if value and value.strip():
                widget['name'] = value.strip()[:80]
        elif choice == 1:
            source = _choose_widget_source()
            if source:
                widget.update(source)
        elif choice == 2:
            value = _ask_menu(widget.get('menu', ''))
            if value is not None:
                if _count_for_menu(data, value, skip_id=widget.get('id')) >= MAX_WIDGETS_PER_MENU:
                    DIALOG.ok('Widget Manager', 'That menu item already has %d widgets.' % MAX_WIDGETS_PER_MENU)
                else:
                    widget['menu'] = str(value)[:80]
        elif choice == 3:
            value = _ask_shape(str(widget.get('aspect') or 'landscape').lower())
            if value is not None:
                widget['aspect'] = value
        elif choice == 4:
            widget['enabled'] = not widget.get('enabled', True)
        elif choice in (5, 6):
            ordered = sorted(data['widgets'], key=lambda item: item.get('order', 0))
            try:
                index = next(i for i, item in enumerate(ordered) if item['id'] == widget['id'])
            except StopIteration:
                index = -1
            step = -1 if choice == 5 else 1
            mine = _menu_name(widget.get('menu')).lower()
            target = index + step
            # skip widgets that belong to other menu items so the move is visible
            while 0 <= target < len(ordered) and _menu_name(ordered[target].get('menu')).lower() != mine:
                target += step
            if index >= 0 and 0 <= target < len(ordered):
                ordered[index], ordered[target] = ordered[target], ordered[index]
                for position, item in enumerate(ordered):
                    item['order'] = position
        elif choice == 7:
            if DIALOG.yesno('Remove widget?', 'Remove "%s" from the Widget Manager?' % widget.get('name', 'Widget')):
                data['widgets'] = [item for item in data['widgets'] if item.get('id') != widget.get('id')]
                for position, item in enumerate(sorted(data['widgets'], key=lambda item: item.get('order', 0))):
                    item['order'] = position
                save_widgets(data)
                DIALOG.notification('Dark Matter', 'Widget removed', xbmcgui.NOTIFICATION_INFO, 2000)
                return
        save_widgets(data)
        # Refresh the widget reference after any list reordering.
        widget = next((item for item in data['widgets'] if item.get('id') == widget.get('id')), widget)


def widget_manager(menu_filter=None):
    while True:
        try:
            data = load_widgets()
        except Exception as exc:
            log('Widget Manager load failed: %s' % exc, xbmc.LOGERROR)
            DIALOG.ok('Dark Matter Widget Manager', str(exc))
            return
        ordered = sorted(data['widgets'], key=lambda item: item.get('order', 0))
        title = 'WIDGET MANAGER'
        if menu_filter:
            wanted = _menu_name(menu_filter).lower()
            ordered = [w for w in ordered if _menu_name(w.get('menu')).lower() == wanted]
            title = 'WIDGETS: %s' % _menu_name(menu_filter).upper()
        labels = ['[COLOR FF00D9FF]+  ADD NEW WIDGET[/COLOR]']
        labels.extend(_widget_summary(item) for item in ordered)
        labels.append('[COLOR FF8C9AA7]ABOUT[/COLOR]')
        choice = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]%s[/COLOR]\n%s widget(s)' % (title, len(ordered)), labels)
        if choice < 0:
            return
        if choice == 0:
            try:
                _add_widget(data, menu_filter)
            except Exception as exc:
                log('Widget creation failed: %s' % exc, xbmc.LOGERROR)
                DIALOG.ok('Widget Manager', 'Could not create the widget.\n\n%s' % exc)
        elif choice == len(labels) - 1:
            DIALOG.ok('Widget Manager', 'Each widget shows under one main menu item (up to %d per item), in the shape you choose. Widgets and menus are applied to the Home screen automatically; the skin may reload briefly after you change them.' % MAX_WIDGETS_PER_MENU)
        else:
            widget = ordered[choice - 1]
            try:
                _edit_widget(data, widget)
            except Exception as exc:
                log('Widget edit failed: %s' % exc, xbmc.LOGERROR)
                DIALOG.ok('Widget Manager', 'Could not update the widget.\n\n%s' % exc)



# Custom Menu Manager 0.3.0 foundation.
# Menu definitions are stored separately from widgets and bottom-bar settings.
MENU_SCHEMA = 1

def _menu_store_path():
    profile = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
    if not xbmcvfs.exists(profile):
        xbmcvfs.mkdirs(profile)
    return os.path.join(profile, 'menus.json')


def load_menus():
    path = _menu_store_path()
    if not xbmcvfs.exists(path):
        return {'schema': MENU_SCHEMA, 'menus': []}
    handle = xbmcvfs.File(path, 'r')
    try:
        raw = handle.read()
    finally:
        handle.close()
    data = json.loads(raw or '{}')
    if not isinstance(data, dict) or not isinstance(data.get('menus'), list):
        raise RuntimeError('Menu data has an unsupported format. Existing menu data was left untouched.')
    if data.get('schema', 1) > MENU_SCHEMA:
        raise RuntimeError('Menu data was created by a newer Helper version.')
    clean = []
    for item in data['menus']:
        if isinstance(item, dict) and item.get('id') and item.get('name') and item.get('action'):
            clean.append(item)
    data['menus'] = clean
    data['schema'] = MENU_SCHEMA
    return data


def save_menus(data):
    path = _menu_store_path()
    temp_path = path + '.tmp'
    backup_path = path + '.bak'
    payload = json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True)
    handle = xbmcvfs.File(temp_path, 'w')
    try:
        handle.write(payload)
    finally:
        handle.close()
    check = xbmcvfs.File(temp_path, 'r')
    try:
        written = check.read()
    finally:
        check.close()
    if written != payload:
        try:
            xbmcvfs.delete(temp_path)
        except Exception:
            pass
        raise RuntimeError('Temporary menu data could not be verified. Existing menu data was preserved.')
    try:
        os.replace(temp_path, path)
        return
    except Exception as replace_error:
        log('Atomic menu replace failed, trying backup-safe fallback: %s' % replace_error, xbmc.LOGWARNING)
    had_original = os.path.exists(path)
    try:
        if os.path.exists(backup_path):
            os.remove(backup_path)
        if had_original:
            os.rename(path, backup_path)
        os.rename(temp_path, path)
        if had_original and os.path.exists(backup_path):
            os.remove(backup_path)
    except Exception as exc:
        try:
            if os.path.exists(path) and os.path.exists(backup_path):
                os.remove(path)
            if had_original and os.path.exists(backup_path):
                os.rename(backup_path, path)
        except Exception as restore_error:
            log('CRITICAL: menu backup restore failed: %s' % restore_error, xbmc.LOGERROR)
        raise RuntimeError('Could not safely save menus.json (%s).' % exc)


def _menu_summary(item):
    state = 'ON' if item.get('enabled', True) else 'OFF'
    where = 'MAIN' if item.get('bar') == 'main' else 'BAR'
    return '%s  [%s]  [%s]' % (item.get('name', 'Menu'), where, state)


WINDOW_FOR_KIND = {'video': 'videos', 'music': 'music', 'image': 'pictures', 'program': 'programs'}
ADDON_TYPE_TO_KIND = [
    ('video', 'Video'),
    ('music', 'Music'),
    ('image', 'Pictures'),
    ('program', 'Program'),
]

KODI_FUNCTIONS = [
    ('Settings', 'ActivateWindow(settings)'),
    ('System settings', 'ActivateWindow(systemsettings)'),
    ('Interface settings', 'ActivateWindow(interfacesettings)'),
    ('Player settings', 'ActivateWindow(playersettings)'),
    ('Media settings', 'ActivateWindow(mediasettings)'),
    ('Add-ons (add-on browser)', 'ActivateWindow(addonbrowser)'),
    ('Favourites', 'ActivateWindow(favouritesbrowser)'),
    ('Search', 'ActivateWindow(searchwindow)'),
    ('Video add-ons', 'ActivateWindow(videos,addons://sources/video/,return)'),
    ('Music add-ons', 'ActivateWindow(music,addons://sources/audio/,return)'),
    ('Program add-ons', 'ActivateWindow(programs,addons://sources/executable/,return)'),
    ('Pictures', 'ActivateWindow(pictures)'),
    ('Weather', 'ActivateWindow(weather)'),
    ('Live TV', 'ActivateWindow(tvchannels)'),
    ('Radio', 'ActivateWindow(radiochannels)'),
    ('TV Guide', 'ActivateWindow(tvguide)'),
    ('Recordings', 'ActivateWindow(tvrecordings)'),
    ('File manager', 'ActivateWindow(filemanager)'),
    ('Profiles', 'ActivateWindow(profiles)'),
    ('Event log', 'ActivateWindow(eventlog)'),
    ('System information', 'ActivateWindow(systeminfo)'),
    ('Power menu', 'ActivateWindow(shutdownmenu)'),
    ('Update video library', 'UpdateLibrary(video)'),
    ('Update music library', 'UpdateLibrary(music)'),
    ('Clean video library', 'CleanLibrary(video)'),
    ('Reload skin', 'ReloadSkin()'),
    ('Restart Kodi', 'RestartApp'),
    ('Quit Kodi', 'Quit'),
]


def _build_action(kind, path):
    window = WINDOW_FOR_KIND.get(kind, 'videos')
    return 'ActivateWindow(%s,"%s",return)' % (window, path.replace('"', '%22'))


def _all_addons():
    """Every enabled user-facing add-on (video, music, pictures, program)."""
    merged = {}
    for kind, _label in ADDON_TYPE_TO_KIND:
        try:
            for addon in get_addons(kind):
                entry = merged.setdefault(addon['addonid'], dict(addon))
                entry.setdefault('kinds', [])
                if kind not in entry['kinds']:
                    entry['kinds'].append(kind)
        except Exception as exc:
            log('Could not list %s add-ons: %s' % (kind, exc), xbmc.LOGWARNING)
    return sorted(merged.values(), key=lambda item: (item.get('name') or item.get('addonid', '')).lower())


def _choose_any_addon():
    addons = _all_addons()
    if not addons:
        DIALOG.ok('Dark Matter', 'No enabled add-ons were found.')
        return None
    labels = []
    for addon in addons:
        kinds = '/'.join(dict(ADDON_TYPE_TO_KIND)[k] for k in addon.get('kinds', []))
        labels.append('%s  [COLOR FF8C9AA7](%s)[/COLOR]' % (addon.get('name') or addon['addonid'], kinds))
    index = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]ALL ADD-ONS[/COLOR]', labels)
    if index < 0:
        return None
    return addons[index]


def _destination_from_addon():
    addon = _choose_any_addon()
    if not addon:
        return None
    addon_id = addon['addonid']
    addon_name = _clean_label(addon.get('name') or addon_id)
    icon = addon.get('thumbnail') or ''
    kinds = addon.get('kinds', [])
    kind = kinds[0] if kinds else 'video'
    if len(kinds) > 1:
        picked = DIALOG.select('Open %s as' % addon_name, [dict(ADDON_TYPE_TO_KIND)[k] for k in kinds])
        if picked < 0:
            return None
        kind = kinds[picked]
    options = ['Choose a category / section inside it', 'Open the add-on itself']
    if kind == 'program':
        options.append('Launch it (run as a program)')
    choice = DIALOG.select(addon_name, options)
    if choice < 0:
        return None
    if choice == 0:
        selected = browse_plugin(addon, kind, pick_folders=True)
        if not selected:
            return None
        return {'name': selected['label'], 'action': _build_action(kind, selected['path']), 'icon': selected.get('icon') or icon}
    if choice == 1:
        return {'name': addon_name, 'action': _build_action(kind, 'plugin://%s/' % addon_id), 'icon': icon}
    return {'name': addon_name, 'action': 'RunAddon(%s)' % addon_id, 'icon': icon}


def _choose_menu_destination():
    """Pick a menu destination from lists instead of typing a path.

    Returns dict(name, action, icon) or None if cancelled."""
    options = [
        'Browse any add-on (video, music, pictures, program)',
        'Kodi function (settings, favourites, PVR, power...)',
        'Kodi library (Movies, TV, Music...)',
        'Type a Kodi action manually',
    ]
    choice = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]CHOOSE MENU DESTINATION[/COLOR]', options)
    if choice < 0:
        return None
    if choice == 0:
        return _destination_from_addon()
    if choice == 1:
        labels = [item[0] for item in KODI_FUNCTIONS]
        selected = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  KODI FUNCTIONS', labels)
        if selected < 0:
            return None
        label, action = KODI_FUNCTIONS[selected]
        return {'name': label, 'action': action, 'icon': ''}
    if choice == 2:
        labels = [item[0] for item in LIBRARY_SOURCES]
        selected = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  KODI LIBRARY', labels)
        if selected < 0:
            return None
        label, kind, path = LIBRARY_SOURCES[selected]
        return {'name': label, 'action': _build_action(kind, path), 'icon': ''}
    value = DIALOG.input('Kodi action or plugin:// destination')
    if not value or not value.strip():
        return None
    return {'name': '', 'action': value.strip(), 'icon': ''}


def _add_menu(data):
    dest = _choose_menu_destination()
    if not dest:
        return
    name = DIALOG.input('Menu name', defaultt=dest['name'])
    if not name or not name.strip():
        return
    action = dest['action']
    icon = dest['icon']
    where = DIALOG.select('Show this menu in', ['Main menu (the carousel)', 'Bottom bar'])
    if where < 0:
        return
    tag = ''
    if where == 0:
        tag = (DIALOG.input('Small tag shown above the name, e.g. STREAM (optional)') or '').strip()[:20]
    menu_id = re.sub(r'[^a-z0-9_]+', '_', name.strip().lower()).strip('_')[:40] or uuid.uuid4().hex[:8]
    if any(item.get('id') == menu_id for item in data['menus']):
        menu_id = '%s_%s' % (menu_id, uuid.uuid4().hex[:4])
    item = {
        'id': menu_id,
        'name': name.strip()[:80],
        'action': action.strip()[:2048],
        'icon': (icon or '').strip()[:1024],
        'enabled': True,
        'bar': 'main' if where == 0 else 'bottom',
        'tag': tag,
        'order': len(data['menus']),
    }
    data['menus'].append(item)
    save_menus(data)
    DIALOG.notification('Dark Matter', 'Custom menu saved: %s' % item['name'], xbmcgui.NOTIFICATION_INFO, 2500)


def _edit_menu(data, item):
    while True:
        options = [
            'Rename: %s' % item.get('name', ''),
            'Change destination: %s' % item.get('action', '')[:55],
            'Change icon',
            'Turn %s' % ('OFF' if item.get('enabled', True) else 'ON'),
            'Move up',
            'Move down',
            'Remove menu',
            'Move to %s' % ('bottom bar' if item.get('bar') == 'main' else 'main menu'),
            'Set background image (main menu)',
            'Set tag: %s' % (item.get('tag') or 'none'),
            'Manage widgets for this menu',
            'Done',
        ]
        choice = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]EDIT CUSTOM MENU[/COLOR]\n%s' % item.get('name', ''), options)
        if choice < 0 or choice == 11:
            return
        if choice == 0:
            value = DIALOG.input('Menu name', defaultt=item.get('name', ''))
            if value and value.strip():
                item['name'] = value.strip()[:80]
        elif choice == 1:
            dest = _choose_menu_destination()
            if dest:
                item['action'] = dest['action'].strip()[:2048]
                if dest.get('icon') and not item.get('icon'):
                    item['icon'] = dest['icon'][:1024]
        elif choice == 2:
            value = DIALOG.input('Icon path (blank clears icon)', defaultt=item.get('icon', ''))
            if value is not None:
                item['icon'] = value.strip()[:1024]
        elif choice == 3:
            item['enabled'] = not item.get('enabled', True)
        elif choice in (4, 5):
            ordered = sorted(data['menus'], key=lambda entry: entry.get('order', 0))
            index = next((i for i, entry in enumerate(ordered) if entry.get('id') == item.get('id')), -1)
            target = index - 1 if choice == 4 else index + 1
            if index >= 0 and 0 <= target < len(ordered):
                ordered[index], ordered[target] = ordered[target], ordered[index]
                for position, entry in enumerate(ordered):
                    entry['order'] = position
        elif choice == 6:
            if DIALOG.yesno('Remove custom menu?', 'Remove "%s" from Dark Matter menu definitions?' % item.get('name', 'Menu')):
                data['menus'] = [entry for entry in data['menus'] if entry.get('id') != item.get('id')]
                for position, entry in enumerate(sorted(data['menus'], key=lambda entry: entry.get('order', 0))):
                    entry['order'] = position
                save_menus(data)
                return
        elif choice == 7:
            item['bar'] = 'bottom' if item.get('bar') == 'main' else 'main'
        elif choice == 8:
            value = DIALOG.browse(2, 'Background image', 'files', '.jpg|.jpeg|.png|.webp', False, False, item.get('background', ''))
            if value:
                item['background'] = value[:1024]
        elif choice == 9:
            value = DIALOG.input('Small tag shown above the name (blank to clear)', defaultt=item.get('tag', ''))
            if value is not None:
                item['tag'] = value.strip()[:20]
        elif choice == 10:
            if item.get('bar') != 'main':
                DIALOG.ok('Custom Menu Manager', 'Widgets show under main menu items. Move this menu to the main menu first.')
            else:
                widget_manager(item.get('id') or item.get('name'))
        save_menus(data)
        item = next((entry for entry in data['menus'] if entry.get('id') == item.get('id')), item)


MAIN_MENU_DEFAULTS = [
    ('movies', 'Movies', 'ActivateWindow(Videos,videodb://movies/titles/,return)', 'special://skin/extras/icons/movie.png', 'Library'),
    ('tvshows', 'TV Shows', 'ActivateWindow(Videos,videodb://tvshows/titles/,return)', 'special://skin/extras/icons/tv.png', 'Library'),
    ('music', 'Music', 'ActivateWindow(Music)', 'special://skin/extras/icons/music.png', 'Media'),
    ('livetv', 'Live TV', 'ActivateWindow(TVChannels)', 'special://skin/extras/icons/livetv.png', 'Live'),
    ('addons', 'Add-ons', 'ActivateWindow(Videos,addons://sources/video/,return)', 'special://skin/extras/icons/addons.png', 'Stream'),
    ('pictures', 'Pictures', 'ActivateWindow(Pictures)', 'special://skin/extras/icons/pictures.png', 'Media'),
    ('weather', 'Weather', 'ActivateWindow(Weather)', 'special://skin/extras/icons/sun.png', 'Info'),
    ('favourites', 'Favourites', 'ActivateWindow(favouritesbrowser)', 'special://skin/extras/icons/favourites.png', 'Saved'),
    ('settings', 'Settings', 'ActivateWindow(settings)', 'special://skin/extras/icons/settings.png', 'System'),
]


def _seed_main_menu(data):
    existing = [m for m in data['menus'] if m.get('bar') == 'main']
    if existing and not DIALOG.yesno('Seed main menu', 'The main menu already has %d item(s). Add the missing default items (Movies, TV Shows, Music, Live TV, Add-ons, Pictures, Weather, Favourites, Settings)?' % len(existing)):
        return
    have = {str(m.get('id')) for m in data['menus']}
    added = 0
    for menu_id, name, action, icon, tag in MAIN_MENU_DEFAULTS:
        if menu_id in have:
            continue
        data['menus'].append({
            'id': menu_id, 'name': name, 'action': action, 'icon': icon, 'tag': tag,
            'enabled': True, 'bar': 'main', 'order': len(data['menus']),
        })
        added += 1
    save_menus(data)
    DIALOG.notification('Dark Matter', 'Main menu: %d default item(s) added' % added, xbmcgui.NOTIFICATION_INFO, 2500)


def custom_menu_manager():
    while True:
        try:
            data = load_menus()
        except Exception as exc:
            log('Custom Menu Manager load failed: %s' % exc, xbmc.LOGERROR)
            DIALOG.ok('Dark Matter Custom Menus', str(exc))
            return
        ordered = sorted(data['menus'], key=lambda item: item.get('order', 0))
        labels = ['[COLOR FF00D9FF]+  ADD CUSTOM MENU[/COLOR]', '[COLOR FF00D9FF]SEED MAIN MENU WITH DEFAULTS[/COLOR]']
        labels.extend(_menu_summary(item) for item in ordered)
        labels.append('[COLOR FF8C9AA7]ABOUT / INTEGRATION STATUS[/COLOR]')
        choice = DIALOG.select('[COLOR FF00D9FF]DARK MATTER[/COLOR]  /  [COLOR FFFFFFFF]CUSTOM MENU MANAGER[/COLOR]\n%s menu(s) configured' % len(ordered), labels)
        if choice < 0:
            return
        if choice == 0:
            try:
                _add_menu(data)
            except Exception as exc:
                log('Custom menu creation failed: %s' % exc, xbmc.LOGERROR)
                DIALOG.ok('Custom Menu Manager', 'Could not create the menu.\n\n%s' % exc)
        elif choice == 1:
            try:
                _seed_main_menu(data)
            except Exception as exc:
                log('Seeding main menu failed: %s' % exc, xbmc.LOGERROR)
                DIALOG.ok('Custom Menu Manager', 'Could not seed the main menu.\n\n%s' % exc)
        elif choice == len(labels) - 1:
            DIALOG.ok('Custom Menu Manager', 'Menus marked MAIN appear in the Home carousel and menus marked BAR in the bottom bar. Widgets assigned to a menu (by its ID or name) appear under that carousel item. Turn on Skin Settings > Use Dark Matter menus for the main menu to replace Skin Shortcuts.')
        else:
            try:
                _edit_menu(data, ordered[choice - 2])
            except Exception as exc:
                log('Custom menu edit failed: %s' % exc, xbmc.LOGERROR)
                DIALOG.ok('Custom Menu Manager', 'Could not update the menu.\n\n%s' % exc)


def main():
    # Kodi normally supplies [default.py, <argument>...].  Keep the parser
    # tolerant of wrappers that include the script filename in the argument
    # list, and normalize whitespace/case before dispatch.
    args = list(sys.argv[1:])
    if args and str(args[0]).lower().endswith('default.py'):
        args = args[1:]
    args = [str(value).strip() for value in args if value is not None]
    command = args[0].lower() if args else ''
    version = ADDON.getAddonInfo('version') or 'unknown'
    log('Started version %s with command arguments: %r' % (version, args))

    if command in ('menus', 'custommenus', 'menu'):
        try:
            custom_menu_manager()
        except Exception as exc:
            log('Custom Menu Manager failed: %s' % exc, xbmc.LOGERROR)
            DIALOG.ok('Dark Matter Custom Menu Manager', 'The manager could not finish.\n\n%s' % exc)
        return
    if command in ('widgets', 'widget', 'manager'):
        try:
            widget_manager()
        except Exception as exc:
            log('Widget Manager failed: %s' % exc, xbmc.LOGERROR)
            DIALOG.ok('Dark Matter Widget Manager', 'The manager could not finish.\n\n%s' % exc)
        return
    if len(args) < 3 or command != 'choose':
        log('Invalid arguments for version %s: %r' % (version, args), xbmc.LOGWARNING)
        return
    kind = args[1].lower()
    try:
        slot = int(args[2])
    except ValueError:
        return
    if kind not in ('video', 'music', 'program') or slot not in range(1, 7):
        log('Unsupported picker request: %r' % args, xbmc.LOGWARNING)
        return
    try:
        addon = choose_addon(kind)
        if not addon:
            return
        if kind == 'program':
            save_program(slot, addon)
            return
        choice = browse_plugin(addon, kind)
        if choice:
            save_video_or_music(slot, choice)
    except Exception as exc:
        log('Picker failed: %s' % exc, xbmc.LOGERROR)
        DIALOG.ok('Dark Matter Helper', 'The add-on picker could not finish.\n\n%s' % exc)


if __name__ == '__main__':
    main()
