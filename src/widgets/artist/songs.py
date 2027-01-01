# starred.py
# handles both starred artists and songs

from gi.repository import Gtk, Adw, GLib, Gio
from ...integrations import secret
from ..song import SongRow
import re, threading, locale, random

@Gtk.Template(resource_path='/com/jeffser/Nocturne/artist/songs.ui')
class ArtistSongsPage(Adw.NavigationPage):
    __gtype_name__ = 'NocturneArtistSongsPage'

    list_el = Gtk.Template.Child()
    search_entry_el = Gtk.Template.Child()
    main_stack = Gtk.Template.Child()
    scrolledwindow = Gtk.Template.Child()
    failed_status_el = Gtk.Template.Child()
    sort_section_el = Gtk.Template.Child()
    filter_button = Gtk.Template.Child()
    offset = 0
    searching = False
    reorder = True
    current_order = ""
    integration_songs = []
    listenbrainz_songs = []
    item_ids = [] #used to populate list

    def __init__(self, model_id:str):
        super().__init__()
        self.id = model_id
        default_str = "playCount" #default sort order, either instance top plays or listenbrainz
        instance_str = _("Top Songs")
        #Add a ListenBrainz sort option if the user is logged into ListenBrainz
        if secret.get_plain_password(schema_type="listenbrainz"):
            instance_str = _("My Top Songs")
            listenbrainz_item = Gio.MenuItem.new(_("ListenBrainz Top Songs"), "sort.sort-order('listenbrainz')")
            self.sort_section_el.insert_item(0, listenbrainz_item)

            settings = Gio.Settings(schema_id="com.jeffser.Nocturne")
            if settings.get_string('default-view-mode-top-songs') == 'listenbrainz':
                default_str = "listenbrainz"
        instance_item = Gio.MenuItem.new(instance_str, "sort.sort-order('playCount')")
        self.sort_section_el.insert_item(0, instance_item)

        #Create popover actions
        self.action_group = Gio.SimpleActionGroup.new()
        favorites_check = Gio.SimpleAction.new_stateful(
            "favorites-only", None, GLib.Variant.new_boolean(False)
        )
        favorites_check.connect("activate", self.on_favorites_toggled)
        self.action_group.add_action(favorites_check)
        self.current_order = default_str
        sort_radios = Gio.SimpleAction.new_stateful(
            "sort-order",
            GLib.VariantType.new('s'),
            GLib.Variant.new_string(default_str)
        )
        sort_radios.connect("activate", self.on_sort_changed)
        self.action_group.add_action(sort_radios)
        self.insert_action_group("sort", self.action_group)

        self.scrolledwindow.get_vadjustment().connect('notify::upper', lambda va, ud: GLib.timeout_add(1000, self.check_scrollbar, va))
        threading.Thread(target=self.fetch_songs, daemon=True).start()

    def fetch_songs(self):
        integration = Gtk.Application.get_default().get_property('integration')
        self.integration_songs = integration.getArtistSongs(self.id)
        self.search()

    def search(self):
        def append_widgets(ids_to_add:list):
            for item_id in ids_to_add:
                row = SongRow(item_id)
                row.set_action_name(None)
                row.set_action_target_value(GLib.Variant('a{sv}', {
                    'songId': GLib.Variant('s', item_id),
                    'songs': GLib.Variant('as', self.item_ids),
                    'originId': GLib.Variant('s', self.id)
                }))
                row.set_action_name('app.play_song_from_list')
                self.list_el.list_el.append(row)

        if self.searching:
            return

        if self.reorder:
            success = self.sort_list()
            if not success:
                return
        self.searching = True

        integration = Gtk.Application.get_default().get_property('integration')
        ids_to_show = []
        query = ""
        if query := self.search_entry_el.get_text():
            current_artist = integration.loaded_models.get(self.id).get_property("name")
            for item_id in self.item_ids:
                if model := integration.loaded_models.get(item_id):
                    artists = " ".join([
                        artist["name"] for artist in model.get_property("artists")
                        if artist["name"] != current_artist
                    ])
                    checker = model.get_property('title') + artists
                    if re.search(query, checker, re.IGNORECASE):
                        ids_to_show.append(item_id)
        else:
            ids_to_show = self.item_ids

        ids_to_show = ids_to_show[:self.offset+30]
        missing_ids = ids_to_show.copy()

        for widget in list(self.list_el.list_el):
            GLib.idle_add(widget.set_visible, widget.id in ids_to_show)
            if widget.id in missing_ids:
                missing_ids.remove(widget.id)

        GLib.idle_add(append_widgets, missing_ids)
        self.offset += 30
        GLib.idle_add(self.update_visibility)
        self.searching = False

    def check_scrollbar(self, adjustment):
        if adjustment.get_upper() <= adjustment.get_page_size():
            threading.Thread(target=self.search).start()

    def reset(self):
        self.offset = 0
        self.searching = False
        self.list_el.list_el.remove_all()

    def restore_list(self):
        for row in list(self.list_el.list_el):
            if row.id != self.item_ids[row.get_index()]:
                self.list_el.list_el.remove(row)

    def load(self):
        self.reload()

    def reload(self):
        self.main_stack.set_visible_child_name('loading')
        self.reset()
        threading.Thread(target=self.search, daemon=True).start()

    def sort_list(self):
        #Get popover menu item states
        sort_order = self.current_order
        favorites_only = self.action_group.lookup_action("favorites-only").get_state().get_boolean()

        integration = Gtk.Application.get_default().get_property('integration')
        if sort_order != "listenbrainz":
            if favorites_only:
                filtered_list = [
                    song for song in self.integration_songs
                    if (model := integration.loaded_models.get(song)) and model.get_property("starred")
                ]
            else:
                filtered_list = self.integration_songs.copy()

            if sort_order == "random":
                random.shuffle(self.item_ids)
            else:
                self.item_ids = sorted(
                    filtered_list,
                    key=lambda item_id: (
                        locale.strxfrm(result) if isinstance((result := integration.loaded_models.get(item_id).get_property(sort_order)), str)
                        else result
                    ),
                    reverse=(sort_order == "playCount")
                )
        else:
            if not self.listenbrainz_songs:
                success, self.listenbrainz_songs = integration.getListenBrainzTopSongs(self.id)
                if sort_order != self.current_order:
                    #Ensure sort hasn't changed during request
                    return
                if not success:
                    self.listenbrainz_songs = []
                    GLib.idle_add(self.main_stack.set_visible_child_name, 'network-failure')
                    return False
            if favorites_only:
                self.item_ids = [
                    song for song in self.listenbrainz_songs
                    if (model := integration.loaded_models.get(song)) and model.get_property("starred")
                ]
            else:
                self.item_ids = self.listenbrainz_songs.copy()
        self.reorder = False
        return True

    def on_favorites_toggled(self, action, parameter):
        self.reorder = True
        current_state = action.get_state().get_boolean()
        action.set_state(GLib.Variant.new_boolean(not current_state))
        if not current_state:
            self.filter_button.add_css_class("accent")
        else:
            self.filter_button.remove_css_class("accent")
        self.reload()

    def on_sort_changed(self, action, parameter):
        choice = parameter.get_string()
        settings = Gio.Settings(schema_id="com.jeffser.Nocturne")
        if choice != self.current_order or choice == "random":
            if choice == 'playCount':
                settings.set_string('default-view-mode-top-songs', 'instance')
            elif choice == 'listenbrainz':
                settings.set_string('default-view-mode-top-songs', 'listenbrainz')
            self.current_order = choice
            self.reorder = True
            action.set_state(parameter)
            self.reload()

    @Gtk.Template.Callback()
    def on_search(self, search_entry):
        if not self.search_entry_el.get_text():
            self.restore_list()
        else:
            self.offset = 0
        threading.Thread(target=self.search, daemon=True).start()

    @Gtk.Template.Callback()
    def scroll_edge_reached(self, scrolledwindow, pos):
        if pos == Gtk.PositionType.BOTTOM and self.offset < len(self.item_ids):
            threading.Thread(target=self.search, daemon=True).start()

    @Gtk.Template.Callback()
    def on_refresh_clicked(self, button):
        self.reload()

    def update_visibility(self):
        for row in list(self.list_el.list_el):
            if row.get_visible():
                self.main_stack.set_visible_child_name('content')
                self.list_el.main_stack.set_visible_child_name('content')
                return
        self.main_stack.set_visible_child_name('no-content')
        self.list_el.main_stack.set_visible_child_name('no-content')
