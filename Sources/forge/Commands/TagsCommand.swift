import ArgumentParser
import ForgeCore
import Foundation

struct TagsCommand: AsyncParsableCommand {
    static let configuration = CommandConfiguration(
        commandName: "tags",
        abstract: "Inspect and safely audit local project tags.",
        subcommands: [TagsScrubCommand.self]
    )
}

struct TagsScrubCommand: AsyncParsableCommand {
    static let configuration = CommandConfiguration(
        commandName: "scrub",
        abstract: "Preview unrecognised local tags (dry-run by default)."
    )

    @Flag(name: .long, help: "Apply exactly the removals shown by the preview.")
    var apply = false

    @Flag(name: .long, help: "Emit JSON.")
    var json = false

    mutating func run() async throws {
        let config = try ConfigLoader.load()
        let store = PlatformTagStore.makeDefault()
        let projects = try await WorkspaceScanner(config: config, tagStore: store).scanProjects()
        let recognised = Set(config.board.metaTags + config.allWorkflowTags + (config.projectTag.map { [$0] } ?? []))
        var rows: [[String: String]] = []
        for project in projects {
            let unknown = project.tags.filter { tag in
                !recognised.contains(tag) && AssigneeTag.normalisedIdentifier(fromRawTag: tag) == nil
            }
            for tag in unknown {
                rows.append(["project": project.name, "path": project.path, "tag": tag,
                             "classification": "unknown", "reason": "not configured workflow/meta/project/assignee tag"])
            }
            if apply, !unknown.isEmpty {
                try store.writeTags(project.tags.filter { !unknown.contains($0) }, at: project.path)
            }
        }
        if json {
            let payload: [String: Any] = ["applied": apply, "changes": rows]
            let data = try JSONSerialization.data(withJSONObject: payload, options: [.prettyPrinted, .sortedKeys])
            print(String(data: data, encoding: .utf8) ?? "{}")
        } else {
            let mode = apply ? "applied" : "dry-run"
            print("tags scrub (\(mode)): \(rows.count) tag(s)")
            for row in rows {
                let path = row["path"] ?? ""
                let tag = row["tag"] ?? ""
                let reason = row["reason"] ?? ""
                print("\(path): \(tag) — \(reason)")
            }
        }
    }
}
