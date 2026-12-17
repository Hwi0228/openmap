package org.openstreetmap.josm.plugins.residentialareagenerator;

import org.openstreetmap.josm.gui.MainApplication;
import org.openstreetmap.josm.plugins.Plugin;
import org.openstreetmap.josm.plugins.PluginInformation;

public final class ResidentialAreaGeneratorPlugin extends Plugin {
    public ResidentialAreaGeneratorPlugin(PluginInformation info) {
        super(info);
        // Plugin actions belong in the dedicated "More tools" menu.
        MainApplication.getMenu().moreToolsMenu.add(new GenerateResidentialAreaAction());
    }
}
