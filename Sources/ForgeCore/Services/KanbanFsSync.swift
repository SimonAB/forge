import Foundation

/// Doctor / sync between portable sidecar and local folder tags.
public enum KanbanFsSync {

    public enum Prefer: String, Sendable {
        case sidecar
        case finder
    }

    public struct Drift: Sendable, Equatable {
        public let project: String
        public let path: String
        public let sidecarColumn: String?
        public let tagColumn: String?
        public let issue: String

        public init(project: String, path: String, sidecarColumn: String?, tagColumn: String?, issue: String) {
            self.project = project
            self.path = path
            self.sidecarColumn = sidecarColumn
            self.tagColumn = tagColumn
            self.issue = issue
        }
    }

    public struct Change: Sendable, Equatable {
        public let project: String
        public let path: String
        public let action: String
        public let detail: String

        public init(project: String, path: String, action: String, detail: String) {
            self.project = project
            self.path = path
            self.action = action
            self.detail = detail
        }
    }

    /// Report portable state disagreements (and missing sidecars when enabled).
    public static func doctor(
        projects: [Project],
        config: ForgeConfig,
        tagStore: any TagWriting = PlatformTagStore.makeDefault()
    ) throws -> [Drift] {
        var drifts: [Drift] = []
        for project in projects {
            let tags = syncTags(from: tagStore, at: project.path)
            let classified = KanbanNexus.classifyTags(tags, config: config)
            let sidecar = try KanbanSidecarStore.load(projectPath: project.path)
            if hasPortableConflict(at: project.path) {
                drifts.append(Drift(project: project.name, path: project.path, sidecarColumn: nil, tagColumn: classified.column, issue: "portable-conflict"))
                continue
            }
            if sidecar == nil, config.nexus.sidecarEnabled, classified.column != nil {
                drifts.append(Drift(
                    project: project.name,
                    path: project.path,
                    sidecarColumn: nil,
                    tagColumn: classified.column,
                    issue: "missing-sidecar"
                ))
                continue
            }
            guard let sidecar else { continue }
            if sidecar.schema < 2 {
                drifts.append(Drift(project: project.name, path: project.path, sidecarColumn: sidecar.column, tagColumn: classified.column, issue: "schema-stale"))
                continue
            }
            if unknownPortableValues(in: sidecar, config: config) {
                drifts.append(Drift(project: project.name, path: project.path, sidecarColumn: sidecar.column, tagColumn: classified.column, issue: "unknown-portable-value"))
                continue
            }
            if !matches(sidecar, classified, config: config) {
                drifts.append(Drift(
                    project: project.name,
                    path: project.path,
                    sidecarColumn: sidecar.schema >= 2 ? config.board.column(forID: sidecar.column ?? "")?.name : sidecar.column,
                    tagColumn: classified.column,
                    issue: (sidecar.schema >= 2 ? config.board.column(forID: sidecar.column ?? "")?.name : sidecar.column) != classified.column ? "column-drift" : "metadata-drift"
                ))
            }
        }
        return drifts
    }

    /// Reconcile sidecar and tags. Dry-run when `apply` is false.
    public static func sync(
        projects: [Project],
        config: ForgeConfig,
        prefer: Prefer = .sidecar,
        apply: Bool,
        tagStore: any TagWriting = PlatformTagStore.makeDefault()
    ) throws -> [Change] {
        var changes: [Change] = []
        for project in projects {
            let tags = syncTags(from: tagStore, at: project.path)
            let classified = KanbanNexus.classifyTags(tags, config: config)
            let sidecar = try KanbanSidecarStore.load(projectPath: project.path)

            if hasPortableConflict(at: project.path) {
                changes.append(Change(project: project.name, path: project.path, action: "portable-conflict", detail: "refusing reconciliation until one sidecar is selected"))
                continue
            }

            if sidecar == nil {
                if classified.column == nil, classified.meta.isEmpty, classified.assignees.isEmpty {
                    continue
                }
                let built = makeSidecar(from: classified, config: config, source: KanbanNexus.Source.migrate)
                changes.append(Change(
                    project: project.name,
                    path: project.path,
                    action: "create-sidecar",
                    detail: built.column ?? "(untagged)"
                ))
                if apply {
                    try KanbanSidecarStore.save(built, projectPath: project.path)
                }
                continue
            }

            guard let current = sidecar else { continue }
            try KanbanSidecarStore.validate(current, config: config)
            if matches(current, classified, config: config) {
                continue
            }

            switch prefer {
            case .sidecar:
                changes.append(Change(
                    project: project.name,
                    path: project.path,
                    action: "sidecar-to-tags",
                    detail: changeDetail(from: classified.column, to: current.column)
                ))
                if apply {
                    try KanbanNexus.applySidecarToTags(
                        path: project.path,
                        sidecar: current,
                        config: config,
                        tagStore: tagStore
                    )
                }
            case .finder:
                let built = makeSidecar(from: classified, config: config, source: KanbanNexus.Source.fsImport)
                changes.append(Change(
                    project: project.name,
                    path: project.path,
                    action: "tags-to-sidecar",
                    detail: changeDetail(from: current.column, to: built.column)
                ))
                if apply {
                    try KanbanSidecarStore.save(built, projectPath: project.path)
                }
            }
        }
        return changes
    }

    /// Bootstrap sidecars from local tags for all projects (dry-run unless apply).
    public static func migrate(
        projects: [Project],
        config: ForgeConfig,
        apply: Bool,
        tagStore: any TagWriting = PlatformTagStore.makeDefault(),
        overwrite: Bool = false
    ) throws -> [Change] {
        var changes: [Change] = []
        for project in projects {
            if hasPortableConflict(at: project.path) {
                changes.append(Change(project: project.name, path: project.path, action: "portable-conflict", detail: "resolve competing sidecars before migration"))
                continue
            }
            if let existing = try KanbanSidecarStore.load(projectPath: project.path), !overwrite {
                if existing.schema >= 2 { continue }
                guard let upgraded = upgradeLegacy(existing, config: config) else {
                    changes.append(Change(project: project.name, path: project.path, action: "schema-stale", detail: "legacy values are not fully resolvable; sidecar left untouched"))
                    continue
                }
                changes.append(Change(project: project.name, path: project.path, action: "upgrade-sidecar", detail: upgraded.column ?? "(untagged)"))
                if apply { try KanbanSidecarStore.save(upgraded, projectPath: project.path) }
                continue
            }
            let tags = syncTags(from: tagStore, at: project.path)
            let classified = KanbanNexus.classifyTags(tags, config: config)
            let built = makeSidecar(from: classified, config: config, source: KanbanNexus.Source.migrate)
            changes.append(Change(
                project: project.name,
                path: project.path,
                action: overwrite ? "overwrite-sidecar" : "create-sidecar",
                detail: built.column ?? "(untagged)"
            ))
            if apply {
                try KanbanSidecarStore.save(built, projectPath: project.path)
            }
        }
        return changes
    }

    /// Paint all projects' tags from sidecars (used on Refresh).
    @discardableResult
    public static func paintAllFromSidecar(
        projects: [Project],
        config: ForgeConfig,
        tagStore: any TagWriting = PlatformTagStore.makeDefault()
    ) throws -> [Change] {
        var changes: [Change] = []
        for project in projects {
            if hasPortableConflict(at: project.path) {
                changes.append(Change(project: project.name, path: project.path, action: "portable-conflict", detail: "resolve competing sidecars before painting"))
                continue
            }
            guard let sidecar = try KanbanSidecarStore.load(projectPath: project.path) else { continue }
            let tags = syncTags(from: tagStore, at: project.path)
            let classified = KanbanNexus.classifyTags(tags, config: config)
            if matches(sidecar, classified, config: config) { continue }
            try KanbanNexus.applySidecarToTags(
                path: project.path,
                sidecar: sidecar,
                config: config,
                tagStore: tagStore
            )
            changes.append(Change(
                project: project.name,
                path: project.path,
                action: "sidecar-to-tags",
                detail: sidecar.column ?? "(untagged)"
            ))
        }
        return changes
    }

    /// Tag order does not change the portable state; assignees accept either spelling.
    private static func makeSidecar(from tags: KanbanNexus.ClassifiedTags, config: ForgeConfig, source: String) -> KanbanSidecar {
        KanbanSidecarStore.make(
            column: tags.workflowTag.flatMap(config.board.columnID(forTag:)),
            workflowTag: nil,
            meta: tags.meta.compactMap(config.board.metaID(forTag:)),
            assignees: tags.assignees,
            source: source
        )
    }

    /// Upgrade schema 1 only when every portable value has an unambiguous ID.
    /// Unknown values remain in the original file for explicit user resolution.
    private static func upgradeLegacy(_ legacy: KanbanSidecar, config: ForgeConfig) -> KanbanSidecar? {
        let column = legacy.column.flatMap { value in
            config.board.column(forID: value)?.id
                ?? config.board.columns.first(where: { $0.name == value })?.id
                ?? legacy.workflowTag.flatMap(config.board.columnID(forTag:))
        } ?? legacy.workflowTag.flatMap(config.board.columnID(forTag:))
        if legacy.column != nil || legacy.workflowTag != nil, column == nil { return nil }
        let meta = legacy.meta.compactMap(config.board.metaID(forTag:))
        guard meta.count == legacy.meta.count else { return nil }
        let assignees = legacy.assignees.map { $0.hasPrefix("#") ? String($0.dropFirst()) : $0 }
        let ids = assignees.map { $0.lowercased() }
        guard Set(ids).count == ids.count else { return nil }
        return KanbanSidecar(schema: 2, column: column, workflowTag: nil, meta: meta,
            assignees: ids, updatedAt: legacy.updatedAt, source: "migrate")
    }

    private static func unknownPortableValues(in sidecar: KanbanSidecar, config: ForgeConfig) -> Bool {
        if let column = sidecar.column, config.board.column(forID: column) == nil { return true }
        return sidecar.meta.contains { config.board.meta(forID: $0) == nil }
    }

    private static func hasPortableConflict(at projectPath: String) -> Bool {
        let dir = URL(fileURLWithPath: projectPath).appendingPathComponent(".forge")
        guard let files = try? FileManager.default.contentsOfDirectory(atPath: dir.path) else { return false }
        return files.contains { name in
            name != "kanban.toml" && name.hasPrefix("kanban") && name.hasSuffix(".toml")
        }
    }

    private static func matches(_ sidecar: KanbanSidecar, _ tags: KanbanNexus.ClassifiedTags, config: ForgeConfig) -> Bool {
        let assignees = Set(sidecar.assignees.map { $0.hasPrefix("#") ? $0 : "#\($0)" })
        // `tags` is display-oriented at this boundary.  Schema-2 callers must
        // resolve IDs before comparison; current display values are retained in
        // board JSON and downstream integrations.
        let sidecarColumn = sidecar.schema >= 2
            ? config.board.column(forID: sidecar.column ?? "")?.name
            : sidecar.column
        let sidecarMeta = sidecar.schema >= 2
            ? Set(sidecar.meta.compactMap(config.board.meta(forID:)).map(\.tag))
            : Set(sidecar.meta)
        return sidecarColumn == tags.column
            && sidecarMeta == Set(tags.meta)
            && assignees == Set(tags.assignees)
    }

    private static func changeDetail(from previous: String?, to next: String?) -> String {
        if previous == next { return "\(next ?? "Untagged"): meta tags or assignees changed" }
        return "\(previous ?? "Untagged") → \(next ?? "Untagged")"
    }
}
