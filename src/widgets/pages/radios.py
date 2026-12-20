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
        self.settings = Gio.Settings(schema_id="com.jeffser.Nocturne")
        default_sort = self.settings.get_string('default-sort-mode-radios')
        default_fav = self.settings.get_boolean('default-filter-favs-only-radios')
        self.set_sort_func(default_sort)

        #Create popover actions
        self.action_group = Gio.SimpleActionGroup.new()
        favorites_check = Gio.SimpleAction.new_stateful(
            "favorites-only", None, GLib.Variant.new_boolean(default_fav)
        )
        favorites_check.connect("activate", self.on_favorites_toggled)
        self.action_group.add_action(favorites_check)
        self.action_group.add_action(favorites_check)
        sort_radios = Gio.SimpleAction.new_stateful(
            "sort-order",
            GLib.VariantType.new('s'),
            GLib.Variant.new_string(default_sort)
        )
        sort_radios.connect("activate", self.on_sort_changed)
        self.action_group.add_action(sort_radios)
        self.insert_action_group("sort", self.action_group)

    def load(self):
        # call in different thread
        integration = Gtk.Application.get_default().get_property('integration')
        self.add_radio_button.set_visible('readonly-radios' not in integration.limitations)
        self.filter_button.set_visible('no-radio-userdata' not in integration.limitations)

        if len(list(self.list_el)) <= 1:
            GLib.idle_add(self.main_stack.set_visible_child_name, 'loading')
            radios = integration.getInternetRadioStations()
            GLib.idle_add(self.reset)
            for id in radios:
                GLib.idle_add(self.list_el.append, SongRow(id))
            GLib.idle_add(self.filter_rows)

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
        if favorites_only:
            self.filter_button.add_css_class("accent")
        else:
            self.filter_button.remove_css_class("accent")
        for child in list(self.list_el):
            child.set_visible(
                child.get_name() != 'GtkListBoxRow'
                and re.search(query, child.get_name(), re.IGNORECASE)
                and not (favorites_only and not child.model.get_property('starred'))
            )
        self.update_visibility()

    def update_visibility(self):
        for row in list(self.list_el):
            if row.get_visible():
                self.main_stack.set_visible_child_name('content')
                return
        self.main_stack.set_visible_child_name('no-content')

    def on_favorites_toggled(self, action, parameter):
        current_state = action.get_state().get_boolean()
        action.set_state(GLib.Variant.new_boolean(not current_state))
        self.settings.set_boolean('default-filter-favs-only-radios', not current_state)
        self.filter_rows()

    def on_sort_changed(self, action, parameter):
        requested_choice = parameter.get_string()
        action.set_state(parameter)
        self.settings.set_string('default-sort-mode-radios', requested_choice)
        self.set_sort_func(requested_choice)
        if requested_choice == "title":
            self.list_el.set_sort_func(self.title_sort_func)
        elif requested_choice == "playCount":
            self.list_el.set_sort_func(self.play_count_sort_func)

    def set_sort_func(self, sort):
        if sort == "title":
            self.list_el.set_sort_func(self.title_sort_func)
        elif sort == "playCount":
            self.list_el.set_sort_func(self.play_count_sort_func)

    def play_count_sort_func(self, r1, r2):
        radioN1 = 0
        radioN2 = 0
        integration = Gtk.Application.get_default().get_property('integration')
        if model1 := integration.loaded_models.get(r1.id):
            radioN1 = model1.get_property('playCount')
        if model2 := integration.loaded_models.get(r2.id):
            radioN2 = model2.get_property('playCount')
        return radioN2 - radioN1

    def title_sort_func(self, r1, r2):
        radioN1 = ""
        radioN2 = ""
        integration = Gtk.Application.get_default().get_property('integration')
        if model1 := integration.loaded_models.get(r1.id):
            radioN1 = model1.get_property('title').casefold()
        if model2 := integration.loaded_models.get(r2.id):
            radioN2 = model2.get_property('title').casefold()

        return GLib.utf8_collate(radioN1, radioN2)
