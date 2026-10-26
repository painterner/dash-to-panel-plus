/* Runs only in the isolated, headless GNOME session created by integration.py. */
const {GLib, Gio, Shell, Meta} = imports.gi;
const Main = imports.ui.main;
const Favorites = imports.ui.appFavorites;
const BASE = 'dash-to-panel@jderose9.github.com';
const PLUS = 'dash-to-panel-plus@ka.local';
const results = [];
let client = null;
let secondClient = null;
const labelClients = [];
function init() {}
function wait(ms) { return new Promise(resolve => GLib.timeout_add(GLib.PRIORITY_DEFAULT, ms, () => { resolve(); return GLib.SOURCE_REMOVE; })); }
function assert(condition, label) { if (!condition) throw new Error(label); results.push(label); }
function jsonEqual(a, b) { return JSON.stringify(a) === JSON.stringify(b); }
function prefs() {
    const dir = Main.extensionManager.lookup(PLUS).dir.get_child('schemas').get_path();
    const source = Gio.SettingsSchemaSource.new_from_directory(dir, Gio.SettingsSchemaSource.get_default(), false);
    return new Gio.Settings({settings_schema: source.lookup('org.gnome.shell.extensions.dash-to-panel-plus', false)});
}
function enable() {
    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 2500, () => { run(); return GLib.SOURCE_REMOVE; });
}
function disable() {}
async function run() {
    let success = false, error = null;
    try {
        const settings = prefs();
        const base = Main.extensionManager.lookup(BASE);
        const plus = Main.extensionManager.lookup(PLUS);
        assert(base.state === 1 && plus.state === 1, 'Both extensions enabled');
        const fav = Favorites.getAppFavorites();
        const baseline = global.settings.get_strv('favorite-apps');
        settings.set_string('workspace-profiles', JSON.stringify({'0': {favorites:['code.desktop','terminator.desktop']}, '1': {favorites:[]}}));
        await wait(200);
        assert(jsonEqual(fav.getFavorites().map(app => app.get_id()), ['code.desktop','terminator.desktop']), 'Workspace 1 custom favorites');
        fav.moveFavoriteToPos('terminator.desktop', 0);
        assert(fav.getFavorites()[0].get_id() === 'terminator.desktop', 'Favorite reordering persisted');
        global.workspace_manager.get_workspace_by_index(1).activate(global.get_current_time());
        await wait(500);
        assert(fav.getFavorites().length === 0, 'Workspace 2 explicitly empty favorites');
        fav.addFavorite('google-chrome.desktop');
        assert(jsonEqual(fav.getFavorites().map(app => app.get_id()), ['google-chrome.desktop']), 'Favorite additions scoped to active workspace');
        assert(jsonEqual(global.settings.get_strv('favorite-apps'), baseline), 'System favorites untouched');
        settings.set_boolean('workspace-favorites', false);
        assert(jsonEqual(fav.getFavorites().map(app => app.get_id()), baseline), 'Workspace toggle restores original favorites');
        settings.set_boolean('workspace-favorites', true);
        settings.set_string('alias-rules', '[{"alias":"dtpp-alias-test","desktopId":"code.desktop"}]');
        const root = GLib.getenv('DTPP_TEST_ROOT');
        client = Gio.Subprocess.new(['/usr/bin/gjs', root + '/tests/window-client.js'], Gio.SubprocessFlags.NONE);
        let window;
        for (let i = 0; i < 25 && !window; i++) {
            await wait(200);
            window = global.get_window_actors().map(actor => actor.meta_window).find(w => w.get_wm_class() === 'dtpp-alias-test');
        }
        assert(!!window, 'Wayland test window created with alias identity');
        window.change_workspace(global.workspace_manager.get_workspace_by_index(1));
        await wait(500);
        const app = Shell.WindowTracker.get_default().get_window_app(window);
        assert(app.get_id() === 'code.desktop', 'Alias resolved to canonical application');
        assert(app.get_windows().includes(window), 'Canonical application includes alias window');
        const taskbar = global.dashToPanel.panels[0].taskbar;
        let icon = taskbar._getAppIcons().find(item => item.window === window);
        assert(icon && icon.app.get_id() === 'code.desktop', 'Taskbar renders canonical alias icon');
        let badge = icon._dtpIconContainer.get_children().find(actor => actor.has_style_class_name && actor.has_style_class_name('dtpp-badge'));
        assert(badge && badge.text === 'AlphaProject' && badge.visible, 'VS Code project badge rendered');
        settings.set_boolean('project-badges', false);
        await wait(200);
        const iconWidthWithoutBadge = icon._dtpIconContainer.width;
        settings.set_boolean('project-badges', true);
        settings.set_int('badge-length', 2); // A saved legacy limit must not truncate text.
        const measurements = [];
        for (const [index, [label, ellipsized]] of [
            ['iiiiiiiiii', false], ['WWWWWWWWWW', true],
            ['中文项目名称测试', true], ['混合 text 项目📁👨‍👩‍👧‍👦', true], ['API', false],
        ].entries()) {
            settings.set_string('window-rules', JSON.stringify([{contains:'Alpha',label,color:'#73b87c',appId:'code.desktop'}]));
            await wait(250);
            assert(badge.text === label && badge.width <= icon.icon.icon.width && icon._dtpIconContainer.width === iconWidthWithoutBadge,
                'Badge fits original icon width: ' + label);
            assert(badge.clutter_text.get_layout().is_ellipsized() === ellipsized,
                'Ellipsis follows rendered width: ' + label);
            measurements.push({label, badgeWidth:badge.width, iconWidth:icon.icon.icon.width, containerWidth:icon._dtpIconContainer.width, ellipsized});
            const [x, y] = icon._dtpIconContainer.get_transformed_position();
            const [width, height] = icon._dtpIconContainer.get_transformed_size();
            const stream = Gio.File.new_for_path(GLib.getenv('DTPP_TEST_OUTPUT') + '/badge-fit-' + index + '.png').replace(null, false, Gio.FileCreateFlags.NONE, null);
            await new Shell.Screenshot().screenshot_area(Math.floor(x)-8, Math.floor(y)-8, Math.ceil(width)+16, Math.ceil(height)+16, stream);
            stream.close(null);
        }
        GLib.file_set_contents(GLib.getenv('DTPP_TEST_OUTPUT') + '/badge-widths.json', JSON.stringify(measurements,null,2));
        assert(badge.width < icon.icon.icon.width, 'Short label background stays tight to the text');
        settings.reset('badge-length');
        const originalSizes = base.settings.get_string('panel-sizes');
        const originalIconSize = icon.icon.iconSize;
        settings.set_string('window-rules', '[{"contains":"Alpha","label":"中文项目名称测试","color":"#abcdef","appId":"code.desktop"}]');
        base.imports.panelSettings.setPanelSize(base.settings, taskbar.dtpPanel.monitor.index, 32);
        await wait(700);
        icon = taskbar._getAppIcons().find(item => item.window === window);
        badge = icon._dtpIconContainer.get_children().find(actor => actor.has_style_class_name && actor.has_style_class_name('dtpp-badge'));
        assert(icon.icon.iconSize < originalIconSize && badge.width <= icon.icon.icon.width && badge.clutter_text.get_layout().is_ellipsized(),
            'Badge width follows a smaller panel icon');
        base.settings.set_string('panel-sizes', originalSizes);
        await wait(700);
        icon = taskbar._getAppIcons().find(item => item.window === window);
        badge = icon._dtpIconContainer.get_children().find(actor => actor.has_style_class_name && actor.has_style_class_name('dtpp-badge'));
        assert(icon.icon.iconSize === originalIconSize && badge.width <= icon.icon.icon.width, 'Badge width follows restored panel size');
        settings.set_string('window-rules', '[{"contains":"Alpha","label":"后端","color":"#abcdef","appId":"code.desktop"}]');
        await wait(250);
        assert(badge.text === '后端', 'Window rule updates existing badge');
        settings.set_boolean('project-badges', false);
        await wait(250);
        assert(!badge.visible, 'Badge toggle removes visual marker');
        settings.set_boolean('project-badges', true);
        settings.set_string('script-actions', JSON.stringify([{name:'Record context', argv:['/usr/bin/python3',root+'/tests/record-argv.py','{title}','{appId}','{workspace}']} ]));
        icon.popupMenu();
        const menu = icon._dtppMenu.menu;
        const scriptMenu = menu._getMenuItems().find(item => item.label && item.label.text === '运行脚本');
        assert(!!scriptMenu, 'Configured script shown in window menu');
        scriptMenu.menu._getMenuItems()[0].activate(null);
        await wait(800);
        const [loaded, data] = GLib.file_get_contents(GLib.getenv('DTPP_TEST_OUTPUT') + '/argv.json');
        const argv = JSON.parse(imports.byteArray.toString(data));
        assert(loaded && jsonEqual(argv, [window.get_title(),'code.desktop','2']), 'Script receives context as separate literal arguments');
        const move = menu._getMenuItems().find(item => item.label && item.label.text === '移动到工作区');
        move.menu._getMenuItems()[2].activate(null);
        await wait(400);
        assert(window.get_workspace().index() === 2, 'Window menu moves only selected window');
        assert(!taskbar._getAppIcons().some(item => item.window === window), 'Moved window hidden from former workspace taskbar');
        window.change_workspace(global.workspace_manager.get_workspace_by_index(1));
        await wait(300);
        settings.set_string('alias-rules', '[{"alias":"dtpp-alias-test","desktopId":"code.desktop"},{"alias":"dtpp-alias-other","desktopId":"terminator.desktop"}]');
        settings.set_string('workspace-profiles', '{"0":{"favorites":["code.desktop"]},"1":{"favorites":[],"order":["terminator.desktop","code.desktop"]}}');
        secondClient = Gio.Subprocess.new(['/usr/bin/gjs', root + '/tests/window-client.js', 'dtpp-alias-other'], Gio.SubprocessFlags.NONE);
        let secondWindow;
        for (let i = 0; i < 25 && !secondWindow; i++) {
            await wait(200);
            secondWindow = global.get_window_actors().map(actor => actor.meta_window).find(w => w.get_wm_class() === 'dtpp-alias-other');
        }
        assert(!!secondWindow, 'Second test application created for ordering');
        secondWindow.change_workspace(global.workspace_manager.get_workspace_by_index(1));
        await wait(400);
        const orderedIds = () => taskbar._getAppIcons().filter(item => item.window === window || item.window === secondWindow).map(item => item.app.get_id());
        assert(jsonEqual(orderedIds(), ['terminator.desktop','code.desktop']), 'Saved running application order applied to real icons');
        settings.set_string('workspace-profiles', '{"0":{"favorites":["code.desktop"]},"1":{"favorites":[],"order":["code.desktop","terminator.desktop"]}}');
        await wait(400);
        assert(jsonEqual(orderedIds(), ['code.desktop','terminator.desktop']), 'Changing saved running order updates real icons');
        // Real title notifications simulate switching the active page/tab.
        const labelCases = [
            ['dtpp-browser', 'dtpp-test-browser.desktop', 'First browser tab — Google Chrome', 'First browser tab', 'Second browser tab — Google Chrome', 'Second browser tab'],
            ['dtpp-terminal', 'dtpp-test-terminal.desktop', '部署日志窗口 — Terminator', '部署日志窗口', 'user@host: ~/work/backend-service', 'backend-service'],
            ['dtpp-cwc', 'me.painterner.codex-workspace-chat.desktop', '/work/contest-auto — Codex Workspace Chat', 'contest-auto', 'bridge-project — Codex Workspace Chat', 'bridge-project'],
        ];
        settings.set_string('alias-rules', JSON.stringify(JSON.parse(settings.get_string('alias-rules')).concat(
            labelCases.map(([alias, desktopId]) => ({alias, desktopId})) )));
        for (const [identity, desktopId, firstTitle, firstLabel, secondTitle, secondLabel] of labelCases) {
            const titleFile = GLib.getenv('DTPP_TEST_OUTPUT') + '/' + identity + '-title.txt';
            GLib.file_set_contents(titleFile, firstTitle);
            labelClients.push(Gio.Subprocess.new(['/usr/bin/gjs', root + '/tests/window-client.js', identity, firstTitle, titleFile], Gio.SubprocessFlags.NONE));
            let labelWindow, labelIcon;
            for (let i = 0; i < 25 && !labelIcon; i++) {
                await wait(200);
                labelWindow = global.get_window_actors().map(actor => actor.meta_window).find(w => w.get_wm_class() === identity);
                if (labelWindow) labelIcon = taskbar._getAppIcons().find(item => item.window === labelWindow);
            }
            assert(labelIcon && labelIcon.app.get_id() === desktopId, identity + ' window identified');
            const marker = labelIcon._dtpIconContainer.get_children().find(actor => actor.has_style_class_name && actor.has_style_class_name('dtpp-badge'));
            assert(marker && marker.visible && marker.text === firstLabel, identity + ' automatic label rendered');
            GLib.file_set_contents(titleFile, secondTitle);
            for (let i = 0; i < 25 && marker.text !== secondLabel; i++) await wait(100);
            assert(marker.text === secondLabel, identity + ' label follows active title changes');
        }
        // Direct lifecycle calls avoid the manager rebasing this test extension itself.
        plus.stateObj.disable();
        await wait(300);
        assert(jsonEqual(fav.getFavorites().map(app => app.get_id()), baseline), 'Disabling enhancement restores baseline favorites');
        assert(Shell.WindowTracker.get_default().get_window_app(window).get_id() !== 'code.desktop', 'Disabling enhancement removes alias override');
        assert(global.dashToPanel.panels[0].taskbar._getAppIcons().every(item => !item._dtppMenu), 'Disabling enhancement removes added menus');
        plus.stateObj.enable();
        await wait(500);
        assert(Shell.WindowTracker.get_default().get_window_app(window).get_id() === 'code.desktop', 'Re-enabling enhancement restores alias behavior');
        assert(jsonEqual(orderedIds(), ['code.desktop','terminator.desktop']), 'Running application order survives enhancement reload');
        success = true;
    } catch (e) { error = e.message + '\n' + e.stack; logError(e, 'DTPP integration'); }
    if (client) client.force_exit();
    if (secondClient) secondClient.force_exit();
    for (const process of labelClients) process.force_exit();
    GLib.file_set_contents(GLib.getenv('DTPP_TEST_OUTPUT') + '/result.json', JSON.stringify({success, results, error}, null, 2));
}
