import AppKit

let app = NSApplication.shared
// Menubar agent: Services must not flash Forge into the foreground.
app.setActivationPolicy(.accessory)

let delegate = AppDelegate()
app.delegate = delegate
app.run()
