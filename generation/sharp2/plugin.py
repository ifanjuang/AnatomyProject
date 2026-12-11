import lichtfeld as lf
from .panel import Sharp2Panel

def on_load():
    lf.register_class(Sharp2Panel)
    lf.ui.set_panel_space(Sharp2Panel.id,lf.ui.PanelSpace.MAIN_PANEL_TAB)

def on_unload():
    lf.unregister_class(Sharp2Panel)
