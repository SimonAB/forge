import Foundation

/// Shared path helpers for the Forge directory layout.
public struct ForgePaths {

    /// Primary Forge home, honouring explicit machine-local configuration.
    public static var defaultHomeDirectory: String {
        (defaultConfigPath() as NSString).deletingLastPathComponent
    }

    /// Explicit home first, followed by Synology Drive and legacy locations.
    public static func configCandidatePaths(
        home: String = NSHomeDirectory(),
        environment: [String: String] = ProcessInfo.processInfo.environment
    ) -> [String] {
        let homeNS = home as NSString
        let configured = ["FORGE_HOME", "FORGE_DIR"].compactMap { key -> String? in
            guard let value = environment[key]?.trimmingCharacters(in: .whitespacesAndNewlines), !value.isEmpty else { return nil }
            return ((value as NSString).expandingTildeInPath as NSString).appendingPathComponent("config.yaml")
        }
        return configured + [
            homeNS.appendingPathComponent("SynologyDrive/Software/Forge/config.yaml"),
            homeNS.appendingPathComponent("Documents/Software/Forge/config.yaml"),
            homeNS.appendingPathComponent("Documents/Forge/config.yaml"),
            homeNS.appendingPathComponent("Documents/Work/Projects/Forge/config.yaml"),
        ]
    }

    /// First existing configuration, or the preferred path for a new install.
    public static func defaultConfigPath(home: String = NSHomeDirectory()) -> String {
        let candidates = configCandidatePaths(home: home)
        return candidates.first(where: { FileManager.default.fileExists(atPath: $0) }) ?? candidates[0]
    }

    private let forgeDir: String

    public init(forgeDir: String) {
        self.forgeDir = forgeDir
    }

    /// Path to the Forge cache directory.
    public var cacheDirectory: String {
        (forgeDir as NSString).appendingPathComponent(".cache")
    }
}
