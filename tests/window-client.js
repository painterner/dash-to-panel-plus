const {GLib} = imports.gi;
GLib.set_prgname(ARGV[0] || 'dtpp-alias-test');
imports.gi.versions.Gtk = '3.0';
const {Gtk} = imports.gi;
Gtk.init(null);
const window = new Gtk.Window({title:ARGV[1] || 'index.ts — AlphaProject — Visual Studio Code', default_width:450, default_height:260});
window.add(new Gtk.Label({label:'Dash to Panel Plus integration test'}));
window.connect('destroy', () => Gtk.main_quit());
window.show_all();
if (ARGV[2]) {
    GLib.timeout_add(GLib.PRIORITY_DEFAULT, 100, () => {
        const [ok, bytes] = GLib.file_get_contents(ARGV[2]);
        if (ok) {
            const title = imports.byteArray.toString(bytes);
            if (title !== window.get_title()) window.set_title(title);
        }
        return GLib.SOURCE_CONTINUE;
    });
}
Gtk.main();
