"""
Tests for the project state manifest (research_pilot/storage/project_state.py).
"""

import pytest

from research_pilot.storage.project_state import (
    ProjectState,
    create_project,
    delete_project,
    list_projects,
    load_project,
    save_project,
)


class TestProjectState:
    def test_creation(self):
        p = ProjectState(project_id="test_001", name="Test Project")
        assert p.project_id == "test_001"
        assert p.name == "Test Project"

    def test_all_sessions_empty_initially(self):
        p = ProjectState(project_id="x")
        for agent in ["scout", "literature", "architect", "runner",
                      "scribe", "analyst", "composer", "reviewer"]:
            assert p.get_session(agent) == ""

    def test_set_and_get_session(self):
        p = ProjectState(project_id="x")
        p.set_session("scout", "scout_abc123")
        assert p.get_session("scout") == "scout_abc123"

    def test_set_session_all_agents(self):
        p = ProjectState(project_id="x")
        agents = ["scout", "literature", "architect", "runner",
                  "scribe", "analyst", "composer", "reviewer"]
        for i, agent in enumerate(agents):
            p.set_session(agent, f"{agent}_{i:03d}")
        for i, agent in enumerate(agents):
            assert p.get_session(agent) == f"{agent}_{i:03d}"

    def test_set_session_unknown_raises(self):
        p = ProjectState(project_id="x")
        with pytest.raises(ValueError):
            p.set_session("unknown_agent", "session_id")

    def test_pipeline_status_pending(self):
        p = ProjectState(project_id="x")
        status = p.pipeline_status()
        assert all(v == "pending" for v in status.values())

    def test_pipeline_status_partial(self):
        p = ProjectState(project_id="x")
        p.set_session("scout", "scout_001")
        p.set_session("literature", "lit_001")
        status = p.pipeline_status()
        assert status["scout"] == "scout_001"
        assert status["literature"] == "lit_001"
        assert status["architect"] == "pending"

    def test_roundtrip_serialisation(self):
        p = ProjectState(
            project_id="proj_123",
            name="My Research Project",
            description="Testing AI agents",
        )
        p.set_session("scout", "scout_abc")
        p.set_session("analyst", "analyst_xyz")
        p.paper_dir = "/path/to/paper"

        d = p.to_dict()
        r = ProjectState.from_dict(d)

        assert r.project_id == "proj_123"
        assert r.name == "My Research Project"
        assert r.description == "Testing AI agents"
        assert r.get_session("scout") == "scout_abc"
        assert r.get_session("analyst") == "analyst_xyz"
        assert r.paper_dir == "/path/to/paper"
        # Unset sessions should be empty
        assert r.get_session("composer") == ""


class TestProjectStatePersistence:
    """Tests that require disk I/O — use monkeypatch to redirect to tmp."""

    @pytest.fixture(autouse=True)
    def patch_projects_dir(self, tmp_path, monkeypatch):
        import research_pilot.storage.project_state as ps_module
        monkeypatch.setattr(ps_module, "_PROJECTS_DIR", tmp_path / "projects")

    def test_create_project_saves_to_disk(self):
        p = create_project("My Research", "A description")
        assert p.project_id != ""
        assert p.name == "My Research"

    def test_load_project_returns_none_for_missing(self):
        result = load_project("nonexistent_id")
        assert result is None

    def test_save_and_load_roundtrip(self):
        p = ProjectState(project_id="save_load_001", name="Save Test")
        p.set_session("scout", "scout_xyz")
        save_project(p)

        loaded = load_project("save_load_001")
        assert loaded is not None
        assert loaded.name == "Save Test"
        assert loaded.get_session("scout") == "scout_xyz"

    def test_list_projects_empty(self):
        projects = list_projects()
        assert projects == []

    def test_list_projects_multiple(self):
        p1 = create_project("Project Alpha")
        p2 = create_project("Project Beta")
        projects = list_projects()
        ids = [p.project_id for p in projects]
        assert p1.project_id in ids
        assert p2.project_id in ids

    def test_delete_project(self):
        p = create_project("Delete Me")
        pid = p.project_id
        result = delete_project(pid)
        assert result is True
        assert load_project(pid) is None

    def test_delete_nonexistent_returns_false(self):
        result = delete_project("i_do_not_exist")
        assert result is False

    def test_create_project_slug_from_name(self):
        p = create_project("Opinion Dynamics for LLMs")
        assert "opinion" in p.project_id.lower()
