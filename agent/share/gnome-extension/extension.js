import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import { Extension } from 'resource:///org/gnome/shell/extensions/extension.js';
const XML = '<node><interface name="rs.lintime.Shell"><method name="Active"><arg type="s" direction="out"/><arg type="s" direction="out"/><arg type="i" direction="out"/></method><method name="Raise"><arg type="ai" direction="in"/><arg type="b" direction="out"/></method><method name="Shot"><arg type="s" direction="in"/></method></interface></node>';
export default class LinTime extends Extension {
  enable() { this._bus = Gio.DBusExportedObject.wrapJSObject(XML, this); this._bus.export(Gio.DBus.session, '/rs/lintime/Shell'); }
  disable() { this._bus?.unexport(); this._bus = null; }
  Active() { const w = global.display.focus_window; return w ? [w.get_gtk_application_id() || w.get_wm_class() || '', w.get_title() || '', w.get_pid()] : ['', '', 0]; }
  Raise(pids) { const w = global.get_window_actors().map((a) => a.meta_window).reverse().find((x) => pids.includes(x.get_pid()) && !x.is_skip_taskbar()); w?.activate(global.get_current_time()); return !!w; }
  ShotAsync([path], call) {
    // only into the private runtime folder, and only from LinTime's own request
    if (!/^\/run\/user\/\d+\/[A-Za-z0-9_]+\/s\.png$/.test(path)) return call.return_value(null);
    const out = Gio.File.new_for_path(path).replace(null, false, Gio.FileCreateFlags.PRIVATE, null), s = new Shell.Screenshot();
    s.screenshot(false, out, (o, r) => { try { o.screenshot_finish(r); } catch (e) { logError(e); } out.close(null); call.return_value(null); });
  }
}
