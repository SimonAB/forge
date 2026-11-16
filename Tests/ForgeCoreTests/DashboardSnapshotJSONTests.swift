import Foundation
import Testing
@testable import ForgeCore

@Test func dashboardKeepsScheduledWorkSeparateFromDeadlines() throws {
    let json = #"""
    {"generated_at":"2026-11-16","columns":{},"active_count":0,
     "world":{"projects":1,"open_tasks":1},"calendar_today":[],
     "due_overdue":[],"due_today":[],"due_upcoming":[],
     "due_counts":{"overdue":0,"today":0,"upcoming":0},"urgent":[],"stuck":[],"stale_count":0,
     "scheduled_tasks":[{"task_id":"plan1","title":"Prepare lecture","project_name":"FoP","project_id":"fop","planned":"2026-11-17"}]}
    """#
    let snapshot = try JSONDecoder().decode(DashboardSnapshotJSON.self, from: Data(json.utf8))
    #expect(snapshot.scheduledTasks.count == 1)
    #expect(snapshot.scheduledTasks.first?.title == "Prepare lecture")
    #expect(snapshot.dueCounts.overdue == 0)
}
