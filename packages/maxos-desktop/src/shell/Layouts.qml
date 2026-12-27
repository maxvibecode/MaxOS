pragma Singleton
import QtQuick

// Short names of keyboard layouts
QtObject {
    readonly property var names: ({ "English (US)": "ENG", "English (UK)": "UK", "German": "DEU", "French": "FRA", "Spanish": "ESP", "Italian": "ITA", "Portuguese": "POR", "Russian": "РУС", "Ukrainian": "УКР", "Polish": "POL", "Greek": "ΕΛ", "Turkish": "TUR", "Japanese": "日本", "Korean": "한", "Hebrew": "עב", "Arabic": "ع" })
    function brief(name) { return names[name] ?? name.replace(/[^\p{L}]/gu, "").slice(0, 3).toUpperCase() }
}
