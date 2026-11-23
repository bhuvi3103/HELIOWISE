import uuid
import pytest
from fastapi.testclient import TestClient


def test_auth_signup_and_me(client: TestClient):
    unique_email = f"test.user.{uuid.uuid4().hex[:8]}@heliowise.com"
    signup_payload = {
        "email": unique_email,
        "password": "StrongPassword2026!",
        "full_name": "Sunil Kumar",
        "phone": "+91 9988776655",
        "role": "manager",
    }
    # 1. Sign up
    resp = client.post("/api/v1/auth/signup", json=signup_payload)
    assert resp.status_code == 201
    data = resp.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert data["user"]["email"] == unique_email
    assert data["user"]["full_name"] == "Sunil Kumar"

    token = data["access_token"]

    # 2. Duplicate signup should be rejected
    dup_resp = client.post("/api/v1/auth/signup", json=signup_payload)
    assert dup_resp.status_code == 400

    # 3. Retrieve verified user identity with token
    me_resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_resp.status_code == 200
    me_data = me_resp.json()
    assert me_data["email"] == unique_email
    assert me_data["full_name"] == "Sunil Kumar"

    # 4. Update profile
    update_resp = client.put(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
        json={"full_name": "Sunil Kumar (Chief Engineer)", "phone": "+91 9988770000"},
    )
    assert update_resp.status_code == 200
    assert update_resp.json()["full_name"] == "Sunil Kumar (Chief Engineer)"


def test_auth_login_success_and_failure(client: TestClient):
    # 1. Successful login with seeded default operator
    login_payload = {
        "email": "operator@heliowise.com",
        "password": "heliowise123",
    }
    resp = client.post("/api/v1/auth/login", json=login_payload)
    assert resp.status_code == 200
    assert "access_token" in resp.json()
    assert resp.json()["user"]["email"] == "operator@heliowise.com"

    # 2. Failed login with wrong password
    bad_login = {
        "email": "operator@heliowise.com",
        "password": "wrong_password!",
    }
    fail_resp = client.post("/api/v1/auth/login", json=bad_login)
    assert fail_resp.status_code == 401


def test_auth_forgot_password(client: TestClient):
    resp = client.post("/api/v1/auth/forgot-password", json={"email": "operator@heliowise.com"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "success"


def test_weather_coordinates_endpoint(client: TestClient):
    resp = client.get("/api/v1/weather/coordinates?latitude=11.9348&longitude=79.8332")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "success"
    assert "current" in data
    assert "temperature_c" in data["current"]
