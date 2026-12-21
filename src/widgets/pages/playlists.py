# playlists.py

from gi.repository import Gtk, Adw, GLib, Gio
from ..playlist import PlaylistRow, PlaylistButton
import threading

@Gtk.Template(resource_path='/com/jeffser/Nocturne/pages/playlists.ui')
class PlaylistsPage(Adw.NavigationPage):
    __gtype_name__ = 'NocturnePlaylistsPage'

    toggle_group_el = Gtk.Template.Child()
    main_stack = Gtk.Template.Child()
    list_el = Gtk.Template.Child()
    wrapbox_el = Gtk.Template.Child()
    scrolledwindow = Gtk.Template.Child()
    end_stack = Gtk.Template.Child()
    search_entry = Gtk.Template.Child()
    offset = 0
    searching = False
    lazy_reload = False

    def __init__(self):
        super().__init__()
        Gio.Settings(schema_id="com.jeffser.Nocturne").bind(
            "default-view-mode-playlists",
            self.toggle_group_el,
            "active-name",
            Gio.SettingsBindFlags.DEFAULT
        )
        self.list_el.set_sort_func(self.title_sort_func)
        self.scrolledwindow.get_vadjustment().connect('notify::upper', lambda va, ud: GLib.timeout_add(1000, self.check_scrollbar, va))

    def check_scrollbar(self, adjustment):
        if adjustment.get_upper() <= adjustment.get_page_size():
            threading.Thread(target=self.search, daemon=True).start()

    def load(self):
        if len(list(self.list_el)) + len(list(self.wrapbox_el)) == 0:
            GLib.idle_add(self.on_search, self.search_entry)

    def refresh_list(self):
        self.reset()
        self.load()

    def reload(self):
        self.lazy_reload = False
        GLib.idle_add(self.refresh_list)

    def do_showing(self):
        if self.lazy_reload:
            self.reload()
        Adw.NavigationPage.do_showing(self)

    def sort(self):
        self.list_el.invalidate_sort()

    def title_sort_func(self, row1, row2):
        title1 = row1.get_title() or ""
        title2 = row2.get_title() or ""
        return (title1.casefold() > title2.casefold()) - (title1.casefold() < title2.casefold())

    def reset(self):
        self.list_el.remove_all()
        for el in list(self.wrapbox_el):
            self.wrapbox_el.remove(el)

    def search(self):
        if self.searching:
            return
        self.searching = True

        search_results = {}
        integration = Gtk.Application.get_default().get_property('integration')
        query = None
        while query != self.search_entry.get_text(): # In case query changes whilst calling integration
            query = self.search_entry.get_text()
            search_results = integration.search(query=query, playlistCount=30, playlistOffset=self.offset)

        for playlist_id in search_results.get('playlist', []):
            results_list = [row for row in list(self.list_el) if row.id == playlist_id]
            if len(results_list) > 0:
                GLib.idle_add(results_list[0].set_visible, True)
            else:
                row = PlaylistRow(playlist_id)
                GLib.idle_add(self.list_el.append, row)

            results_wrapbox = [button for button in list(self.wrapbox_el) if button.id == playlist_id]
            if len(results_wrapbox) > 0:
                GLib.idle_add(results_wrapbox[0].set_visible, True)
            else:
                button = PlaylistButton(playlist_id)
                GLib.idle_add(self.wrapbox_el.append, button)

        GLib.idle_add(self.end_stack.set_visible_child_name, 'end' if len(search_results.get('playlist', [])) < 30 else 'loading')
        self.offset += 30
        self.searching = False
        GLib.idle_add(self.update_visibility)

    @Gtk.Template.Callback()
    def on_search(self, search_entry):
        self.offset = 0
        for widget in list(self.list_el) + list(self.wrapbox_el):
            widget.set_visible(False)
        threading.Thread(target=self.search, daemon=True).start()

    @Gtk.Template.Callback()
    def scroll_edge_reached(self, scrolledwindow, pos):
        if pos == Gtk.PositionType.BOTTOM and self.end_stack.get_visible_child_name() == 'loading':
            threading.Thread(target=self.search, daemon=True).start()

    def update_visibility(self):
        for row in list(self.list_el) + list(self.wrapbox_el):
            if row.get_visible():
                self.main_stack.set_visible_child_name('content')
                return
        self.main_stack.set_visible_child_name('no-content')
