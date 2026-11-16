import Foundation

/// Central write path for project kanban: sidecar + local tags (+ archive side effects).
public enum KanbanNexus {

    public enum Source {
        public static let forgeMove = "forge-move"
        public static let projectTag = "project-tag"
        public static let fsImport = "fs-import"
        public static let ofRefresh = "of-refresh"
        public static let migrate = "migrate"
        public static let fsSync = "fs-sync"
    }

    /// Set the workflow column on local tags and, when enabled, the portable sidecar.
    public static func setWorkflowColumn(
        path: String,
        column: String,
        config: ForgeConfig,
        tagStore: any TagWriting = PlatformTagStore.makeDefault(),
        forgeDir: String? = nil,
        folderName: String? = nil,
        previousColumn: String? = nil,
        source: String = Source.forgeMove,
        writeSidecar: Bool? = nil
    ) throws {
        guard let colConfig = config.board.columns.first(where: { $0.name == column }) else {
            throw OmniJSBridgeError.evaluationFailed("Unknown board column \(column)")
        }

        let shouldSidecar = writeSidecar ?? config.nexus.sidecarEnabled
        var inferredPrevious = previousColumn
        var existingTags = try canonicalTags(path: path, config: config, tagStore: tagStore)

        if inferredPrevious == nil {
            for tag in existingTags {
                if let col = config.column(forTag: tag) {
                    inferredPrevious = col.name
                    break
                }
            }
        }

        // Canonical portable state is committed before replaceable local paint.
        // Build the future local state without mutating it so a paint failure can
        // always be repaired by `forge fs sync --prefer sidecar --apply`.
        var futureTags = existingTags
        futureTags.removeAll { config.column(forTag: $0) != nil }
        if !futureTags.contains(colConfig.tag) { futureTags.append(colConfig.tag) }
        if shouldSidecar {
            let classified = classifyTags(futureTags, config: config)
            let sidecar = KanbanSidecarStore.make(
                column: colConfig.id,
                workflowTag: nil,
                meta: classified.meta.compactMap(config.board.metaID(forTag:)),
                assignees: classified.assignees,
                source: source
            )
            try KanbanSidecarStore.save(sidecar, projectPath: path)
        }
        do {
            try tagStore.writeTags(futureTags, at: path)
        } catch {
            if shouldSidecar { throw ProjectionError.savedButNotPainted(path) }
            throw error
        }
        existingTags = futureTags

        if let forgeDir, let folderName {
            try KanbanArchivePolicy.noteColumnTransition(
                folderName: folderName,
                path: path,
                previousColumn: inferredPrevious,
                newColumn: column,
                config: config,
                forgeDir: forgeDir,
                tagStore: tagStore
            )
            // Re-read after archive policy (may strip Completed).
            existingTags = (try? readAllTags(tagStore, at: path)) ?? existingTags
        }

        // Archive policy may have adjusted local metadata; persist that final
        // portable snapshot after its explicit local transition.
        if shouldSidecar, existingTags != futureTags {
            let classified = classifyTags(existingTags, config: config)
            try KanbanSidecarStore.save(KanbanSidecarStore.make(
                column: colConfig.id, workflowTag: nil,
                meta: classified.meta.compactMap(config.board.metaID(forTag:)),
                assignees: classified.assignees, source: source
            ), projectPath: path)
        }
    }

    /// Persist meta/assignee changes into the sidecar (when enabled) without changing column.
    public static func syncSidecarFromTags(
        path: String,
        config: ForgeConfig,
        tagStore: any TagWriting = PlatformTagStore.makeDefault(),
        source: String = Source.projectTag
    ) throws {
        guard config.nexus.sidecarEnabled else { return }
        try KanbanSidecarStore.requireNoConflict(projectPath: path)
        if let existing = try KanbanSidecarStore.load(projectPath: path) {
            try KanbanSidecarStore.validate(existing, config: config)
        }
        let tags = try readAllTags(tagStore, at: path)
        let classified = classifyTags(tags, config: config)
        let sidecar = KanbanSidecarStore.make(
            column: classified.workflowTag.flatMap(config.board.columnID(forTag:)),
            workflowTag: nil,
            meta: classified.meta.compactMap(config.board.metaID(forTag:)),
            assignees: classified.assignees,
            source: source
        )
        try KanbanSidecarStore.save(sidecar, projectPath: path)
    }

    /// Paint local tags from sidecar (workflow + meta + assignees; preserves other tags).
    public static func applySidecarToTags(
        path: String,
        sidecar: KanbanSidecar,
        config: ForgeConfig,
        tagStore: any TagWriting = PlatformTagStore.makeDefault()
    ) throws {
        try KanbanSidecarStore.requireNoConflict(projectPath: path)
        try KanbanSidecarStore.validate(sidecar, config: config)
        let tags = try projectedTags(existing: readAllTags(tagStore, at: path), sidecar: sidecar, config: config)
        try tagStore.writeTags(tags, at: path)
    }

    /// Replace only Forge-managed native fields, preserving unrelated labels.
    private static func projectedTags(existing: [String], sidecar: KanbanSidecar, config: ForgeConfig) throws -> [String] {
        try KanbanSidecarStore.validate(sidecar, config: config)
        var tags = existing
        tags.removeAll { config.column(forTag: $0) != nil }
        let metaSet = Set(config.board.metaTags)
        tags.removeAll { metaSet.contains($0) }
        tags.removeAll { AssigneeTag.normalisedIdentifier(fromRawTag: $0) != nil }

        if let workflow = sidecar.schema >= 2
            ? config.board.column(forID: sidecar.column ?? "")?.tag
            : sidecar.workflowTag ?? config.board.columns.first(where: { $0.name == sidecar.column })?.tag {
            tags.append(workflow)
        }
        let portableMeta = sidecar.schema >= 2
            ? sidecar.meta.compactMap(config.board.meta(forID:)).map(\.tag)
            : sidecar.meta
        tags.append(contentsOf: portableMeta)
        for person in sidecar.assignees {
            let tag = person.hasPrefix("#") ? person : "#\(person)"
            if !tags.contains(tag) { tags.append(tag) }
        }
        return tags
    }

    /// Canonical portable fields win even when native metadata is absent or stale.
    public static func canonicalTags(path: String, config: ForgeConfig, tagStore: any TagWriting) throws -> [String] {
        guard config.nexus.sidecarEnabled else { return try readAllTags(tagStore, at: path) }
        try KanbanSidecarStore.requireNoConflict(projectPath: path)
        guard let sidecar = try KanbanSidecarStore.load(projectPath: path) else { return try readAllTags(tagStore, at: path) }
        // Canonical state remains writable when native attributes cannot be read.
        let tags = (try? readAllTags(tagStore, at: path)) ?? []
        return try projectedTags(existing: tags, sidecar: sidecar, config: config)
    }

    /// Persist a single explicit metadata edit without importing stale native state.
    public static func changeProjectTag(path: String, tag: String, adding: Bool, config: ForgeConfig,
        tagStore: any TagWriting = PlatformTagStore.makeDefault()) throws {
        var tags = try canonicalTags(path: path, config: config, tagStore: tagStore)
        if adding {
            if !tags.contains(tag) { tags.append(tag) }
        } else {
            tags.removeAll { $0 == tag }
        }
        if config.nexus.sidecarEnabled {
            let fields = classifyTags(tags, config: config)
            try KanbanSidecarStore.save(KanbanSidecarStore.make(
                column: fields.workflowTag.flatMap(config.board.columnID(forTag:)), workflowTag: nil,
                meta: fields.meta.compactMap(config.board.metaID(forTag:)), assignees: fields.assignees,
                source: Source.projectTag), projectPath: path)
        }
        do {
            try tagStore.writeTags(tags, at: path)
        } catch {
            if config.nexus.sidecarEnabled { throw ProjectionError.savedButNotPainted(path) }
            throw error
        }
    }

    public enum ProjectionError: Error, CustomStringConvertible {
        case savedButNotPainted(String)
        public var description: String {
            switch self {
            case .savedButNotPainted(let path):
                return "Portable state saved at \(path); local tag paint failed. Retry forge fs sync --apply."
            }
        }
    }

    public struct ClassifiedTags: Sendable {
        public let workflowTag: String?
        public let column: String?
        public let meta: [String]
        public let assignees: [String]
    }

    public static func classifyTags(_ tags: [String], config: ForgeConfig) -> ClassifiedTags {
        var workflowTag: String?
        var columnName: String?
        var metaTags: [String] = []
        var assignees: [String] = []
        let metaTagSet = Set(config.board.metaTags)
        for tag in tags {
            if let person = AssigneeTag.normalisedIdentifier(fromRawTag: tag) {
                assignees.append(person.hasPrefix("#") ? person : "#\(person)")
                continue
            }
            if metaTagSet.contains(tag) {
                metaTags.append(tag)
                continue
            }
            if workflowTag == nil, let col = config.column(forTag: tag) {
                workflowTag = col.tag
                columnName = col.name
            }
        }
        return ClassifiedTags(
            workflowTag: workflowTag,
            column: columnName,
            meta: metaTags,
            assignees: assignees
        )
    }

    private static func readAllTags(_ store: any TagWriting, at path: String) throws -> [String] {
        if let finder = store as? FinderTagStore {
            return try finder.readTags(at: path)
        }
        if let xattr = store as? XattrTagStore {
            return try xattr.readTags(at: path)
        }
        return store.tags(at: path)
    }
}
