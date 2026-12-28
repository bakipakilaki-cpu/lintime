import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import { Extension } from 'resource:///org/gnome/shell/extensions/extension.js';
export default class Sign extends Extension {
  enable() {
    this._box = new St.BoxLayout({ reactive: false, style: 'spacing: 10px; padding: 9px 16px; border-radius: 10px; background-color: rgba(7,63,40,0.92);' });
    this._box.add_child(new St.Icon({ gicon: Gio.icon_new_for_string('/usr/share/icons/hicolor/scalable/apps/lintime.svg'), icon_size: 24 }));
    this._box.add_child(new St.Label({ text: 'Secured by LinTime', y_align: Clutter.ActorAlign.CENTER, style: 'color: #ffffff; font-weight: bold; font-size: 15px;' }));
    Main.layoutManager.uiGroup.add_child(this._box);
    this._ids = [[Main.layoutManager, Main.layoutManager.connect('monitors-changed', () => this._place())], [this._box, this._box.connect('notify::size', () => this._place())]];
    this._place();
  }
  _place() {  // bottom right, just above the button that GNOME keeps in that corner
    const m = Main.layoutManager.primaryMonitor; if (!m || !this._box) return;
    Main.layoutManager.uiGroup.set_child_above_sibling(this._box, null);
    this._box.set_position(m.x + m.width - Math.ceil(this._box.width) - 24, m.y + m.height - Math.ceil(this._box.height) - 96);
  }
  disable() { this._ids?.forEach(([o, i]) => o.disconnect(i)); this._ids = null; this._box?.destroy(); this._box = null; }
}
