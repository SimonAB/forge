import Foundation
import Testing
@testable import ForgeCore

@Suite("Relocation")
struct RelocationTests {
    private func fixture() throws -> (URL, ForgeConfig, InMemoryTagStore) {
        let root = FileManager.default.temporaryDirectory.appendingPathComponent("forge-relocation-\(UUID())")
        try FileManager.default.createDirectory(at: root, withIntermediateDirectories: true)
        let config = ForgeConfig(projectRoots: [root.path],
            board: ForgeConfig.defaultConfig(projectRoots: [root.path]).board,
            nexus: NexusConfig(sidecarEnabled: true), projectTag: "🔥 Forge")
        return (root, config, InMemoryTagStore())
    }

    @Test func movePreservesPortableMetadataWithoutNativeTags() throws {
        let (root, config, store) = try fixture()
        defer { try? FileManager.default.removeItem(at: root) }
        try KanbanSidecarStore.save(KanbanSidecar(column: "plan", meta: ["urgent"], assignees: ["alice"]), projectPath: root.path)
        try KanbanNexus.setWorkflowColumn(path: root.path, column: "Watch", config: config, tagStore: store)
        let loaded = try KanbanSidecarStore.load(projectPath: root.path)
        let saved = try #require(loaded)
        #expect(saved.column == "watch")
        #expect(saved.meta == ["urgent"])
        #expect(saved.assignees == ["alice"])
        #expect(store.tags(at: root.path).contains("#alice"))
    }

    @Test func canonicalEmptyFieldsClearStaleNativeState() throws {
        let (root, config, store) = try fixture()
        defer { try? FileManager.default.removeItem(at: root) }
        let project = root.appendingPathComponent("Demo")
        try KanbanSidecarStore.save(KanbanSidecar(), projectPath: project.path)
        store.setTags(["Coding 🤖", "URGENT ⚠️", "#Alice"], at: project.path)
        let projects = try WorkspaceScanner(config: config, tagStore: store).scanProjects()
        let found = try #require(projects.first)
        #expect(found.column == nil)
        #expect(found.metaTags.isEmpty)
        #expect(found.assignees.isEmpty)
    }

    @Test func conflictsBlockMoveRefreshAndMigration() throws {
        let (root, config, store) = try fixture()
        defer { try? FileManager.default.removeItem(at: root) }
        let original = KanbanSidecar(column: "plan", meta: ["urgent"])
        try KanbanSidecarStore.save(original, projectPath: root.path)
        try "schema = 2".write(to: root.appendingPathComponent(".forge/kanban conflict.toml"), atomically: true, encoding: .utf8)
        let before = try String(contentsOfFile: KanbanSidecarStore.path(forProjectDirectory: root.path), encoding: .utf8)
        #expect(throws: (any Error).self) {
            try KanbanNexus.setWorkflowColumn(path: root.path, column: "Watch", config: config, tagStore: store)
        }
        let project = Project(name: "Demo", path: root.path, tags: [], workflowTag: nil, column: nil, metaTags: [], assignees: [])
        #expect(try KanbanFsSync.paintAllFromSidecar(projects: [project], config: config, tagStore: store).map(\.action) == ["portable-conflict"])
        #expect(try KanbanFsSync.migrate(projects: [project], config: config, apply: true, tagStore: store, overwrite: true).map(\.action) == ["portable-conflict"])
        #expect(try String(contentsOfFile: KanbanSidecarStore.path(forProjectDirectory: root.path), encoding: .utf8) == before)
        #expect(store.tags(at: root.path).isEmpty)
    }

    @Test func invalidPortableValuesNeverPaint() throws {
        let (root, config, store) = try fixture()
        defer { try? FileManager.default.removeItem(at: root) }
        store.setTags(["Plan 📐", "Unrelated"], at: root.path)
        #expect(throws: (any Error).self) {
            try KanbanNexus.applySidecarToTags(path: root.path,
                sidecar: KanbanSidecar(column: "unknown", meta: ["unknown"]), config: config, tagStore: store)
        }
        #expect(store.tags(at: root.path) == ["Plan 📐", "Unrelated"])
    }

    @Test func metadataEditPreservesCanonicalColumnAndAssignees() throws {
        let (root, config, store) = try fixture()
        defer { try? FileManager.default.removeItem(at: root) }
        try KanbanSidecarStore.save(KanbanSidecar(column: "watch", assignees: ["alice"]), projectPath: root.path)
        try KanbanNexus.changeProjectTag(path: root.path, tag: "URGENT ⚠️", adding: true, config: config, tagStore: store)
        let saved = try KanbanSidecarStore.load(projectPath: root.path)
        #expect(saved?.column == "watch")
        #expect(saved?.assignees == ["alice"])
        #expect(saved?.meta == ["urgent"])
    }

    @Test(arguments: ["garbage", "schema = 99", "schema = 2\nmeta = [123]", "schema = 2\nmeta = [\"unfinished]"])
    func malformedSidecarIsRejected(text: String) {
        #expect(throws: (any Error).self) { try KanbanSidecarStore.decode(text) }
    }

    @Test func invalidSidecarIsReportedDuringDiscovery() throws {
        let (root, config, store) = try fixture()
        defer { try? FileManager.default.removeItem(at: root) }
        let directory = root.appendingPathComponent("Demo/.forge")
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        try "schema = 99".write(to: directory.appendingPathComponent("kanban.toml"), atomically: true, encoding: .utf8)
        #expect(throws: (any Error).self) { try WorkspaceScanner(config: config, tagStore: store).scanProjects() }
    }

    @Test func synologyConfigPrecedesLegacyPaths() {
        let candidates = ForgePaths.configCandidatePaths(home: "/fixture", environment: [:])
        #expect(candidates.first == "/fixture/SynologyDrive/Software/Forge/config.yaml")
        #expect(candidates.contains("/fixture/Documents/Software/Forge/config.yaml"))
        #expect(ForgePaths.configCandidatePaths(home: "/fixture", environment: ["FORGE_HOME": "/custom"]).first == "/custom/config.yaml")
    }
}
