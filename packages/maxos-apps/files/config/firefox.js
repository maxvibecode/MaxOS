// How Firefox starts on MaxOS. Everything here can be changed in its settings.
pref("widget.use-xdg-desktop-portal.file-picker", 1);
pref("widget.use-xdg-desktop-portal.mime-handler", 1);
pref("browser.aboutwelcome.enabled", false);
pref("datareporting.policy.firstRunURL", "");
pref("browser.startup.homepage_override.mstone", "ignore");
pref("browser.tabs.warnOnClose", false);
// Close to how other browsers behave on Windows
pref("middlemouse.paste", false);
pref("general.autoScroll", true);
pref("browser.tabs.insertAfterCurrent", true);
// Give memory back early on small computers
pref("browser.tabs.unloadOnLowMemory", true);
// Nothing that reports, advertises, experiments or asks other servers without need. Updates, protection
// lists, safe browsing, video decoders and the check for sign-in pages of hotel networks stay on.
pref("app.normandy.enabled", false);
pref("app.shield.optoutstudies.enabled", false);
pref("toolkit.telemetry.reportingpolicy.firstRun", false);
pref("browser.region.update.enabled", false);
pref("browser.region.network.url", "");
pref("browser.topsites.useRemoteSetting", false);
pref("browser.topsites.contile.enabled", false);
pref("browser.newtabpage.activity-stream.default.sites", "");
pref("browser.newtabpage.activity-stream.unifiedAds.tiles.enabled", false);
pref("browser.newtabpage.activity-stream.unifiedAds.spocs.enabled", false);
pref("browser.newtabpage.activity-stream.discoverystream.enabled", false);
pref("browser.newtabpage.activity-stream.feeds.telemetry", false);
pref("browser.newtabpage.activity-stream.telemetry", false);
pref("browser.newtabpage.activity-stream.showWeather", false);
pref("browser.newtabpage.activity-stream.system.showWeather", false);
