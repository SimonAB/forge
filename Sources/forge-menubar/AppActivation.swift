import AppKit

/// Keep Forge as a menubar agent (``.accessory``) so Services / shortcuts do not
/// flash a Forge window. Promote to ``.regular`` only while a UI window is up.
@MainActor
enum AppActivation {
    /// Run with no Dock tile / no accidental frontmost flash (Services, background work).
    static func preferAccessory() {
        if NSApp.activationPolicy() != .accessory {
            NSApp.setActivationPolicy(.accessory)
        }
    }

    /// Show a Forge window: Dock + activation allowed.
    static func presentWindow(_ present: () -> Void) {
        if NSApp.activationPolicy() != .regular {
            NSApp.setActivationPolicy(.regular)
        }
        present()
        NSApp.activate(ignoringOtherApps: true)
    }

    /// After the last Forge window closes, return to menubar-only mode.
    static func demoteIfNoWindows() {
        let visible = NSApp.windows.contains { $0.isVisible && $0.canBecomeKey }
        if !visible {
            preferAccessory()
        }
    }

    /// Hide immediately at Service entry (safe from a non-main Service thread).
    nonisolated static func hideForQuietService() {
        let apply: @MainActor () -> Void = {
            NSApp.hide(nil)
            preferAccessory()
        }
        if Thread.isMainThread {
            MainActor.assumeIsolated(apply)
        } else {
            DispatchQueue.main.sync {
                MainActor.assumeIsolated(apply)
            }
        }
    }
}
