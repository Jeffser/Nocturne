# page.py

from gi.repository import GObject, Gtk, Gdk, Adw, GLib
from ..song import SongRow
from ...integrations import models
from ...constants import CONTEXT_ALBUM, get_cover_size
from ..containers import get_context_buttons_list
import threading, io
from colorthief import ColorThief

class DiscIndicator(Gtk.ListBoxRow):
    __gtype_name__ = 'NocturneDiscIndicator'

    def __init__(self, discNumber:int):
        self.discNumber = discNumber

        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        box.set_halign(Gtk.Align.START)
        box.set_valign(Gtk.Align.CENTER)
        icon = Gtk.Image.new_from_icon_name("cd-symbolic")
        label = Gtk.Label(
            label=_("Disc {}").format(self.discNumber),
            xalign=0,
            halign=Gtk.Align.START,
            css_classes=["title-2"]
        )
        box.append(icon)
        box.append(label)

        super().__init__(
            child=box,
            css_classes=["p10"],
            activatable=False
        )

@Gtk.Template(resource_path='/com/jeffser/Nocturne/album/page.ui')
class AlbumPage(Adw.NavigationPage):
    __gtype_name__ = 'NocturneAlbumPage'

    model = GObject.Property(type=models.Album)

    clamp_el = Gtk.Template.Child()
    star_el = Gtk.Template.Child()
    song_list_el = Gtk.Template.Child()
    context_wrap_el = Gtk.Template.Child()
    song_spinner_el = Gtk.Template.Child()
    cover_el = Gtk.Template.Child()

    def __init__(self, id:str):
        self.id = id
        integration = Gtk.Application.get_default().get_property('integration')
        integration.verifyAlbum(self.id, True)
        super().__init__(
            model=integration.loaded_models.get(self.id)
        )
        context = CONTEXT_ALBUM.copy()
        del context['show-artist']
        if 'no-downloads' in integration.limitations:
            del context['download']
        context_buttons = get_context_buttons_list(context, self.id)
        for btn in context_buttons:
            if btn.get_name() != 'show-artist':
                self.context_wrap_el.append(btn)
        integration = Gtk.Application.get_default().get_property('integration')
        integration.connect_to_model(self.id, 'song', self.update_song_list)
        self.song_list_el.list_el.set_sort_func(self.song_list_sort_func)

    def song_list_sort_func(self, r1, r2):
        trackN1 = 0
        discN1 = 0
        trackN2 = 0
        discN2 = 0
        integration = Gtk.Application.get_default().get_property('integration')
        if isinstance(r1, DiscIndicator):
            trackN1 = -1
            discN1 = r1.discNumber
        else:
            if model1 := integration.loaded_models.get(r1.id):
                trackN1 = model1.get_property('track')
                discN1 = model1.get_property('discNumber')
        if isinstance(r2, DiscIndicator):
            trackN2 = -1
            discN2 = r2.discNumber
        else:
            if model2 := integration.loaded_models.get(r2.id):
                trackN2 = model2.get_property('track')
                discN2 = model2.get_property('discNumber')
        if discN1 == discN2:
            return trackN1 - trackN2
        else:
            return discN1 - discN2

    def update_background(self, raw_bytes:bytes):
        def run():
            img_io = io.BytesIO(raw_bytes)
            color = ColorThief(img_io).get_color(quality=10)
            css = f"""
            clamp {{
                transition: background .2s;
                background: linear-gradient(180deg, color-mix(in srgb, rgb({','.join([str(c) for c in color])}) 50%, transparent), transparent 30%);
                background-size: 100% 1000px;
                background-repeat: no-repeat;
            }}
            """
            provider = Gtk.CssProvider()
            provider.load_from_data(css.encode())
            GLib.idle_add(self.clamp_el.get_style_context().add_provider,
                provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        if raw_bytes:
            threading.Thread(target=run, daemon=True).start()

    def update_song_list(self, song_list:list):
        # Generation token so overlapping calls can't interleave their queued idle mutations.
        generation = getattr(self, '_song_list_generation', 0) + 1
        self._song_list_generation = generation
        def is_current():
            return getattr(self, '_song_list_generation', None) == generation
        def add_row(song_id):
            song_row = SongRow(song_id)
            song_row.set_property('cover-visible', False)
            self.song_list_el.list_el.append(song_row)
        def run():
            integration = Gtk.Application.get_default().get_property('integration')
            GLib.idle_add(lambda: is_current() and self.song_list_el.list_el.remove_all())
            GLib.idle_add(lambda: is_current() and self.song_list_el.main_stack.set_visible_child_name('content' if len(song_list) > 0 else 'no-content'))
            GLib.idle_add(self.song_spinner_el.set_visible, bool(len(song_list)))
            song_ids = [s.get('id') for s in song_list]
            discs = []
            for song_id in song_ids:
                if not song_id in integration.loaded_models:
                    integration.verifySong(song_id, use_threading=False)

                model = integration.loaded_models.get(song_id)
                discNumber = model.get_property('discNumber')
                if discNumber > 0 and discNumber not in discs:
                    discs.append(discNumber)
                GLib.idle_add(lambda sid=song_id: is_current() and add_row(sid))
            if len(discs) > 1:
                for disc in discs:
                    GLib.idle_add(lambda d=disc: is_current() and self.song_list_el.list_el.append(DiscIndicator(d)))

            GLib.idle_add(lambda: is_current() and self.song_list_el.list_el.invalidate_sort())
            GLib.idle_add(lambda: is_current() and self.connect_rows())
            GLib.idle_add(self.song_spinner_el.set_visible, False)
        if len(list(self.song_list_el.list_el)) != len(song_list):
            threading.Thread(target=run, daemon=True).start()

    def connect_rows(self):
        song_ids = []

        def set_action(row):
            row.set_action_name(None)
            row.set_action_target_value(GLib.Variant('a{sv}', {
                'songId': GLib.Variant('s', row.id),
                'songs': GLib.Variant('as', song_ids),
                'originId': GLib.Variant('s', self.id)
            }))
            row.set_action_name('app.play_song_from_list')

        for row in list(self.song_list_el.list_el):
            if isinstance(row, SongRow):
                song_ids.append(row.id)
        for row in list(self.song_list_el.list_el):
            if isinstance(row, SongRow):
                GLib.idle_add(set_action, row)

    @Gtk.Template.Callback()
    def format_page_title(self, obj, default_title, value) -> GLib.Variant:
        return default_title if not value else value

    @Gtk.Template.Callback()
    def format_rating_icon_name(self, obj, rating:int, index):
        return "starred-symbolic" if rating >= index else "non-starred-symbolic"

    @Gtk.Template.Callback()
    def format_action_target(self, obj, value, variant) -> GLib.Variant:
        return GLib.Variant(variant, value)

    @Gtk.Template.Callback()
    def format_pixel_size(self, obj, has_paintable:bool, size_key:str) -> int:
        size = get_cover_size(size_key, dp=True)
        return size if has_paintable else size/2

    @Gtk.Template.Callback()
    def format_cover_paintable(self, obj, has_paintable:bool, model_id:str, size:str) -> Gdk.Paintable:
        if has_paintable:
            self.cover_el.remove_css_class('p60')
            integration = Gtk.Application.get_default().get_property('integration')
            paintable = integration.getCoverArtPaintable(model_id, size)
            self.update_background(paintable.save_to_png_bytes().get_data())
            return paintable
        else:
            self.cover_el.add_css_class('p60')
            return Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).lookup_icon(
                'music-queue-symbolic',
                None,
                get_cover_size(size) / 2,
                1,
                Gtk.TextDirection.NONE,
                0
            )

    @Gtk.Template.Callback()
    def format_to_bool(self, obj, value) -> bool:
        return bool(value)

    @Gtk.Template.Callback()
    def format_starred_tooltip_text(self, obj, starred:bool) -> str:
        return _("Favorite") if starred else _("Not Favorite")

    @Gtk.Template.Callback()
    def format_starred_icon_name(self, obj, starred:bool) -> str:
        if starred:
            self.star_el.add_css_class('accent')
            self.star_el.remove_css_class('dim-label')
        else:
            self.star_el.remove_css_class('accent')
            self.star_el.add_css_class('dim-label')
        return "heart-filled-symbolic" if starred else "heart-outline-thick-symbolic"

    @Gtk.Template.Callback()
    def change_rating(self, button):
        target_value = GLib.Variant('a{sv}', {
            'model_id': GLib.Variant('s', self.id),
            'rating': GLib.Variant('i', int(button.get_name()))
        })
        self.get_root().activate_action("app.set_rating", target_value)

    def reload(self):
        pass

