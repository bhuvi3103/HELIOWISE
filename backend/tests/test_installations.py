"""Tests for Solar Installations Retrieval & Error Handling"""


def test_list_installations(client):
    """Verifies that all 4 pilot installations are retrieved with verified metadata."""
    response = client.get("/api/v1/installations")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 4
    inst_ids = [inst["installation_id"] for inst in data["installations"]]
    assert "INST_PUD_001" in inst_ids
    assert "INST_PUD_002" in inst_ids
    assert "INST_CHE_001" in inst_ids
    assert "INST_CHE_002" in inst_ids


def test_get_valid_installation(client):
    """Verifies retrieving a specific installation by ID."""
    response = client.get("/api/v1/installations/INST_CHE_001")
    assert response.status_code == 200
    data = response.json()
    assert data["installation_id"] == "INST_CHE_001"
    assert data["location_name"] == "Chennai"
    assert data["capacity_kw"] == 10.0
    assert data["tilt_deg"] == 14.9
    assert data["azimuth_deg"] == 172.0
    assert data["module_type"] == "Polycrystalline"


def test_get_invalid_installation_returns_404(client):
    """Verifies that an unknown installation ID triggers an explicit 404 error."""
    response = client.get("/api/v1/installations/UNKNOWN_INSTALLATION_999")
    assert response.status_code == 404
    data = response.json()
    assert "detail" in data
    assert "not found" in data["detail"].lower()
