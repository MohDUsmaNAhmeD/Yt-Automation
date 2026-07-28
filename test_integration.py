import unittest
import asyncio
from directorai.core.models import ProjectState, TimelineItem
from directorai.pipeline.project_manager import ProjectManager
from directorai.agents.agent_action_service import AgentActionService

class TestIntegrationArchitecture(unittest.TestCase):
    def setUp(self):
        self.pm = ProjectManager()
        self.action_service = AgentActionService(self.pm)
        self.project_id = "test-project-101"
        self.state = self.pm.create_project(self.project_id, "Test Documentary", "Script content...")
        
        # Add initial item
        self.pm.execute_timeline_command(self.project_id, "InsertClip", {
            "title": "Intro Clip",
            "startTime": 0.0,
            "duration": 5.0
        })

    def test_single_project_state(self):
        proj = self.pm.get_project(self.project_id)
        self.assertIsNotNone(proj)
        self.assertEqual(len(proj.timeline), 1)
        self.assertEqual(proj.timeline[0].title, "Intro Clip")

    def test_timeline_commands(self):
        # Insert second clip
        self.pm.execute_timeline_command(self.project_id, "InsertClip", {
            "title": "Second Clip",
            "startTime": 5.0,
            "duration": 4.0
        })
        proj = self.pm.get_project(self.project_id)
        self.assertEqual(len(proj.timeline), 2)

        # Split clip
        first_item_id = proj.timeline[0].timelineItemId
        self.pm.execute_timeline_command(self.project_id, "SplitClip", {
            "timelineItemId": first_item_id,
            "splitTime": 2.5
        })
        self.assertEqual(len(proj.timeline), 3)

        # Undo split
        self.pm.undo_timeline(self.project_id)
        self.assertEqual(len(proj.timeline), 2)

    def test_agent_action_intent(self):
        async def run_action():
            return await self.action_service.handle_action(
                self.project_id,
                "Replace the second clip with darker cinematic footage.",
                {}
            )
        res = asyncio.run(run_action())
        self.assertEqual(res["status"], "success")

if __name__ == "__main__":
    unittest.main()
