package org.openstreetmap.josm.plugins.residentialareagenerator;
import org.openstreetmap.josm.gui.MainApplication;
import org.openstreetmap.josm.plugins.Plugin;
import org.openstreetmap.josm.plugins.PluginInformation;
public final class ResidentialAreaGeneratorPlugin extends Plugin {
 public ResidentialAreaGeneratorPlugin(PluginInformation info) {
  super(info);
  MainApplication.getMenu().moreToolsMenu.add(new GenerateResidentialAreaAction());
 }
}