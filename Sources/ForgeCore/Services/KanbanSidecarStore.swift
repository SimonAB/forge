import Foundation

/// Portable kanban state stored at `<project>/.forge/kanban.toml`.
public struct KanbanSidecar: Sendable, Equatable {
    public var schema: Int
    public var column: String?
    public var workflowTag: String?
    public var meta: [String]
    public var assignees: [String]
    public var updatedAt: Date
    public var source: String

    public init(
        schema: Int = 2,
        column: String? = nil,
        workflowTag: String? = nil,
        meta: [String] = [],
        assignees: [String] = [],
        updatedAt: Date = Date(),
        source: String = "forge-move"
    ) {
        self.schema = schema
        self.column = column
        self.workflowTag = workflowTag
        self.meta = meta
        self.assignees = assignees
        self.updatedAt = updatedAt
        self.source = source
    }
}

/// Read/write `<project>/.forge/kanban.toml` (minimal TOML, no extra dependency).
public enum KanbanSidecarStore {
    public static let relativePath = ".forge/kanban.toml"

    /// Absolute path to the sidecar for a project directory.
    public static func path(forProjectDirectory projectPath: String) -> String {
        (projectPath as NSString).appendingPathComponent(relativePath)
    }

    /// Load sidecar if present; returns nil when missing.
    public static func load(projectPath: String) throws -> KanbanSidecar? {
        let url = URL(fileURLWithPath: path(forProjectDirectory: projectPath))
        guard FileManager.default.fileExists(atPath: url.path) else { return nil }
        let text = try String(contentsOf: url, encoding: .utf8)
        return try decode(text)
    }

    /// Write sidecar (creates `.forge/` as needed).
    public static func save(_ sidecar: KanbanSidecar, projectPath: String) throws {
        try requireNoConflict(projectPath: projectPath)
        guard (1...2).contains(sidecar.schema) else { throw StateError.invalid("unsupported schema") }
        let filePath = path(forProjectDirectory: projectPath)
        let dir = (filePath as NSString).deletingLastPathComponent
        try FileManager.default.createDirectory(
            atPath: dir,
            withIntermediateDirectories: true,
            attributes: nil
        )
        try encode(sidecar).write(toFile: filePath, atomically: true, encoding: .utf8)
    }

    /// Build a sidecar snapshot from classified tag lists.
    public static func make(
        column: String?,
        workflowTag: String?,
        meta: [String],
        assignees: [String],
        source: String,
        updatedAt: Date = Date()
    ) -> KanbanSidecar {
        KanbanSidecar(
            schema: 2,
            column: column,
            // schema 2 derives local paint from stable column id.  Keep this
            // parameter for source compatibility with legacy callers only.
            workflowTag: nil,
            meta: meta,
            assignees: assignees.map { $0.hasPrefix("#") ? String($0.dropFirst()) : $0 },
            updatedAt: updatedAt,
            source: source
        )
    }

    public enum StateError: Error, CustomStringConvertible {
        case conflict(String)
        case invalid(String)
        public var description: String {
            switch self {
            case .conflict(let path): return "portable-conflict: resolve competing sidecars at \(path) before writing"
            case .invalid(let detail): return "invalid portable state: \(detail)"
            }
        }
    }

    /// Competing ordinary files require an explicit choice; timestamps cannot decide.
    public static func hasConflict(projectPath: String) -> Bool {
        let directory = (projectPath as NSString).appendingPathComponent(".forge")
        guard let names = try? FileManager.default.contentsOfDirectory(atPath: directory) else { return false }
        return names.contains { $0 != "kanban.toml" && $0.hasPrefix("kanban") && $0.hasSuffix(".toml") }
    }

    public static func requireNoConflict(projectPath: String) throws {
        if hasConflict(projectPath: projectPath) { throw StateError.conflict(projectPath) }
    }

    /// Refuse state that cannot be represented without dropping information.
    public static func validate(_ sidecar: KanbanSidecar, config: ForgeConfig) throws {
        guard (1...2).contains(sidecar.schema) else { throw StateError.invalid("unsupported schema \(sidecar.schema)") }
        if let column = sidecar.column {
            let resolved = sidecar.schema == 2 ? config.board.column(forID: column)
                : config.board.columns.first { $0.name == column }
            guard resolved != nil else { throw StateError.invalid("unknown column \(column)") }
        }
        for meta in sidecar.meta {
            let known = sidecar.schema == 2 ? config.board.meta(forID: meta) != nil
                : config.board.metaID(forTag: meta) != nil
            guard known else { throw StateError.invalid("unknown meta \(meta)") }
        }
    }

    // MARK: - TOML

    public static func encode(_ sidecar: KanbanSidecar) -> String {
        var lines: [String] = [
            "schema = \(sidecar.schema)",
        ]
        if let column = sidecar.column {
            lines.append("column = \(tomlString(column))")
        }
        if sidecar.schema < 2, let workflowTag = sidecar.workflowTag {
            lines.append("workflow_tag = \(tomlString(workflowTag))")
        }
        lines.append("meta = \(tomlArray(sidecar.meta))")
        lines.append("assignees = \(tomlArray(sidecar.assignees))")
        lines.append("updated_at = \(tomlString(iso8601(sidecar.updatedAt)))")
        lines.append("source = \(tomlString(sidecar.source))")
        lines.append("")
        return lines.joined(separator: "\n")
    }

    public static func decode(_ text: String) throws -> KanbanSidecar {
        var schema = 1
        var column: String?
        var workflowTag: String?
        var meta: [String] = []
        var assignees: [String] = []
        var updatedAt = Date()
        var source = "migrate"

        var seen: Set<String> = []
        for rawLine in text.split(whereSeparator: \.isNewline) {
            let line = rawLine.trimmingCharacters(in: .whitespaces)
            if line.isEmpty || line.hasPrefix("#") { continue }
            guard let eq = line.firstIndex(of: "=") else { throw StateError.invalid("malformed TOML assignment") }
            let key = line[..<eq].trimmingCharacters(in: .whitespaces)
            let value = line[line.index(after: eq)...].trimmingCharacters(in: .whitespaces)
            guard seen.insert(key).inserted else { throw StateError.invalid("duplicate key \(key)") }
            switch key {
            case "schema":
                guard let parsed = Int(value), (1...2).contains(parsed) else {
                    throw StateError.invalid("unsupported or malformed schema")
                }
                schema = parsed
            case "column":
                column = try quotedString(value)
            case "workflow_tag":
                workflowTag = try quotedString(value)
            case "meta":
                meta = try parseArray(value)
            case "assignees":
                assignees = try parseArray(value)
            case "updated_at":
                guard let date = parseISO8601(try quotedString(value)) else {
                    throw StateError.invalid("invalid updated_at")
                }
                updatedAt = date
            case "source":
                source = try quotedString(value)
            default:
                throw StateError.invalid("unknown key \(key)")
            }
        }
        guard !seen.isEmpty else { throw StateError.invalid("empty sidecar") }
        return KanbanSidecar(
            schema: schema,
            column: column,
            workflowTag: workflowTag,
            meta: meta,
            assignees: assignees,
            updatedAt: updatedAt,
            source: source
        )
    }

    private static func tomlString(_ value: String) -> String {
        "\"\(value.replacingOccurrences(of: "\\", with: "\\\\").replacingOccurrences(of: "\"", with: "\\\""))\""
    }

    private static func tomlArray(_ values: [String]) -> String {
        "[" + values.map(tomlString).joined(separator: ", ") + "]"
    }

    private static func unquote(_ value: String) -> String? {
        var v = value.trimmingCharacters(in: .whitespaces)
        guard v.count >= 2, v.first == "\"", v.last == "\"" else {
            return v.isEmpty ? nil : v
        }
        v.removeFirst()
        v.removeLast()
        return v
            .replacingOccurrences(of: "\\\"", with: "\"")
            .replacingOccurrences(of: "\\\\", with: "\\")
    }

    private static func quotedString(_ value: String) throws -> String {
        guard value.count >= 2, value.first == "\"", value.last == "\"" else {
            throw StateError.invalid("expected quoted string")
        }
        return unquote(value) ?? ""
    }

    private static func parseArray(_ value: String) throws -> [String] {
        var v = value.trimmingCharacters(in: .whitespaces)
        guard v.hasPrefix("["), v.hasSuffix("]") else { throw StateError.invalid("expected string array") }
        v.removeFirst()
        v.removeLast()
        if v.trimmingCharacters(in: .whitespaces).isEmpty { return [] }
        // Each entry must be quoted; reject bare numbers/booleans rather than
        // silently reinterpreting them as portable IDs.
        let pattern = #"^\s*"(?:[^"\\]|\\["\\])*"\s*(?:,\s*"(?:[^"\\]|\\["\\])*"\s*)*,?\s*$"#
        guard v.range(of: pattern, options: .regularExpression) != nil else {
            throw StateError.invalid("malformed string array")
        }
        var items: [String] = []
        var current = ""
        var inQuote = false
        var escape = false
        for ch in v {
            if escape {
                current.append(ch)
                escape = false
                continue
            }
            if ch == "\\" {
                escape = true
                continue
            }
            if ch == "\"" {
                inQuote.toggle()
                continue
            }
            if ch == ",", !inQuote {
                let item = current.trimmingCharacters(in: .whitespaces)
                if !item.isEmpty { items.append(item) }
                current = ""
                continue
            }
            current.append(ch)
        }
        let last = current.trimmingCharacters(in: .whitespaces)
        if !last.isEmpty { items.append(last) }
        return items
    }

    private static func iso8601(_ date: Date) -> String {
        let f = ISO8601DateFormatter()
        f.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        return f.string(from: date)
    }

    private static func parseISO8601(_ value: String) -> Date? {
        let fractional = ISO8601DateFormatter()
        fractional.formatOptions = [.withInternetDateTime, .withFractionalSeconds]
        if let date = fractional.date(from: value) { return date }
        let basic = ISO8601DateFormatter()
        basic.formatOptions = [.withInternetDateTime]
        return basic.date(from: value)
    }
}
