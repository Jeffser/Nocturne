# row.py

from gi.repository import GObject, Gtk, Adw, GLib, Gio, Gdk
from ...integrations import models
from ...constants import CONTEXT_ALBUM, get_cover_size
from ..containers import ContextContainer

@Gtk.Template(resource_path='/com/jeffser/Nocturne/album/row.ui')
class AlbumRow(Adw.ActionRow):
    __gtype_name__ = 'NocturneAlbumRow'

    model = GObject.Property(type=models.Album)

    menu_button_el = Gtk.Template.Child()
    cover_el = Gtk.Template.Child()

    def __init__(self, id:str):
        self.id = id
        integration = Gtk.Application.get_default().get_property('integration')
        integration.verifyAlbum(self.id, minimal=True)
        super().__init__(
            model=integration.loaded_models.get(self.id)
        )
        settings = Gio.Settings(schema_id="com.jeffser.Nocturne")
        settings.bind(
            "show-context-button",
            self.menu_button_el,
            "visible",
            Gio.SettingsBindFlags.DEFAULT
        )

    @Gtk.Template.Callback()
    def format_action_target(self, obj, value, variant) -> GLib.Variant:
        return GLib.Variant(variant, value)

    @Gtk.Template.Callback()
    def format_cover_paintable(self, obj, has_paintable:bool, model_id:str, size:str) -> Gdk.Paintable:
        if has_paintable:
            self.cover_el.remove_css_class('p12')
            integration = Gtk.Application.get_default().get_property('integration')
            return integration.getCoverArtPaintable(model_id, size)
        else:
            self.cover_el.add_css_class('p12')
            return Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).lookup_icon(
                'music-note-symbolic',
                None,
                get_cover_size(size) / 2,
                1,
                Gtk.TextDirection.NONE,
                0
            )

    @Gtk.Template.Callback()
    def format_pixel_size(self, obj, has_paintable:bool, size_key:str) -> int:
        size = get_cover_size(size_key, dp=True)
        return size if has_paintable else size/2

    @Gtk.Template.Callback()
    def on_context_button_active(self, button, gparam):
        integration = Gtk.Application.get_default().get_property('integration')
        if 'no-downloads' in integration.limitations:
            del context['download']

        button.get_popover().set_child(ContextContainer(context, self.id))

    @Gtk.Template.Callback()
    def show_popover(self, *args):
        rect = Gdk.Rectangle()
        if len(args) == 4:
            rect.x, rect.y = args[2], args[3]
        else:
            rect.x, rect.y = args[1], args[2]

        context = CONTEXT_ALBUM.copy()
        integration = Gtk.Application.get_default().get_property('integration')
        if 'no-downloads' in integration.limitations:
            del context['download']

        popover = Gtk.Popover(
            child=ContextContainer(context, self.id),
            pointing_to=rect,
            has_arrow=False
        )
        popover.set_parent(self)
        popover.popup()


