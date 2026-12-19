# radios.py

from gi.repository import Gtk, Adw, GLib, Gio, Adw
from ..song import SongRow
import re, threading

@Gtk.Template(resource_path='/com/jeffser/Nocturne/pages/radios.ui')
class RadiosPage(Adw.NavigationPage):
    __gtype_name__ = 'NocturneRadiosPage'

    main_stack = Gtk.Template.Child()
    add_radio_button = Gtk.Template.Child()
    filter_button = Gtk.Template.Child()
    search_entry_el = Gtk.Template.Child()
    list_el = Gtk.Template.Child()

    def __init__(self):
        #Create popover actions
        self.action_group = Gio.SimpleActionGroup.new()
        favorites_check = Gio.SimpleAction.new_stateful(
            "favorites-only", None, GLib.Variant.new_boolean(False)
        )
        favorites_check.connect("activate", self.on_favorites_toggled)
        self.action_group.add_action(favorites_check)
        self.insert_action_group("sort", self.action_group)

    def load(self):
        # call in different thread
        integration = Gtk.Application.get_default().get_property('integration')
        self.add_radio_button.set_visible('readonly-radios' not in integration.limitations)
        self.filter_button.set_visible('no-favorite-radio' not in integration.limitations)

        if len(list(self.list_el)) <= 1:
            GLib.idle_add(self.main_stack.set_visible_child_name, 'loading')
            radios = integration.getInternetRadioStations()
            GLib.idle_add(self.reset)
            for id in radios:
                GLib.idle_add(self.list_el.append, SongRow(id))
            GLib.idle_add(self.update_visibility)

    def reload(self):
        self.reset()
        self.load()

    def reset(self):
        GLib.idle_add(self.list_el.remove_all)

    @Gtk.Template.Callback()
    def on_search(self, search_entry):
        self.filter_rows()

    def filter_rows(self):
        query = self.search_entry_el.get_text()
        favorites_only = self.action_group.lookup_action("favorites-only").get_state().get_boolean()
        for child in list(self.list_el):
            child.set_visible(
                child.get_name() != 'GtkListBoxRow'
                and re.search(query, child.get_name(), re.IGNORECASE)
                and not (favorites_only and not child.model.get_property('starred'))
            )
        GLib.idle_add(self.update_visibility)

    def update_visibility(self):
        for row in list(self.list_el):
            if row.get_visible():
                self.main_stack.set_visible_child_name('content')
                return
        self.main_stack.set_visible_child_name('no-content')

    def on_favorites_toggled(self, action, parameter):
        current_state = action.get_state().get_boolean()
        action.set_state(GLib.Variant.new_boolean(not current_state))
        if not current_state:
            self.filter_button.add_css_class("accent")
        else:
            self.filter_button.remove_css_class("accent")
        self.filter_rows()
