import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

import app as easyply


class EasyPlyTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.env_patcher = patch.dict(
            os.environ,
            {"DATABASE_URL": "", "POSTGRES_URL": "", "POSTGRES_PRISMA_URL": ""},
        )
        self.env_patcher.start()
        self.temporary_directory = tempfile.TemporaryDirectory()
        easyply.DATABASE_PATH = Path(self.temporary_directory.name) / "test.db"
        easyply._INITIALIZED_TARGETS.clear()
        self.client = TestClient(easyply.app)
        self.client.__enter__()
        session = self.client.get("/api/session").json()
        self.csrf = session["csrf_token"]

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)
        self.temporary_directory.cleanup()
        self.env_patcher.stop()

    def headers(self) -> dict[str, str]:
        return {"X-CSRF-Token": self.csrf}

    def test_homepage_serves_html(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertIn("text/html", response.headers["content-type"])
        self.assertIn("<title>EasyPly", response.text)

    def register(self, email: str = "student@example.edu") -> None:
        response = self.client.post(
            "/api/auth/register",
            headers=self.headers(),
            json={"name": "Alex Student", "email": email, "password": "secure-password"},
        )
        self.assertEqual(response.status_code, 201, response.text)
        self.csrf = self.client.get("/api/session").json()["csrf_token"]

    def test_registration_login_and_csrf_protection(self) -> None:
        denied = self.client.post(
            "/api/auth/register",
            json={"name": "Alex", "email": "alex@example.edu", "password": "secure-password"},
        )
        self.assertEqual(denied.status_code, 403)

        self.register()
        self.assertEqual(self.client.get("/api/session").json()["user"]["email"], "student@example.edu")
        self.client.post("/api/auth/logout", headers=self.headers(), json={})
        self.csrf = self.client.get("/api/session").json()["csrf_token"]
        login = self.client.post(
            "/api/auth/login",
            headers=self.headers(),
            json={"email": "student@example.edu", "password": "secure-password"},
        )
        self.assertEqual(login.status_code, 200, login.text)
        self.csrf = self.client.get("/api/session").json()["csrf_token"]
        incorrect = self.client.post(
            "/api/auth/login",
            headers=self.headers(),
            json={"email": "student@example.edu", "password": "not-the-password"},
        )
        self.assertEqual(incorrect.status_code, 401)

    def test_job_crud_letter_prep_and_account_isolation(self) -> None:
        self.register()
        extracted = self.client.post(
            "/api/parse-offer",
            headers=self.headers(),
            json={
                "text": "Data Analyst Intern\nCompany: Acme Labs\nLocation: Paris\n"
                "Application deadline: 15 January 2027\nRequirements include Python and SQL.",
            },
        )
        self.assertEqual(extracted.status_code, 200, extracted.text)
        self.assertEqual(extracted.json()["company"], "Acme Labs")
        self.assertEqual(extracted.json()["location"], "Paris")
        self.assertIn("Python and SQL", extracted.json()["description"])

        profile = self.client.patch(
            "/api/profile",
            headers=self.headers(),
            json={
                "name": "Alex Student",
                "university": "Example University",
                "degree": "M2 Data Science",
                "skills": "Python, SQL",
                "achievements": "Built a student analytics dashboard",
            },
        )
        self.assertEqual(profile.status_code, 200, profile.text)
        job = self.client.post(
            "/api/jobs",
            headers=self.headers(),
            json={**extracted.json(), "status": "applied"},
        )
        self.assertEqual(job.status_code, 201, job.text)
        job_id = job.json()["id"]
        self.assertTrue(job.json()["applied_on"])

        letter = self.client.post(
            f"/api/jobs/{job_id}/letter", headers=self.headers(), json={}
        )
        self.assertEqual(letter.status_code, 200, letter.text)
        self.assertIn("Acme Labs", letter.json()["cover_letter"])
        self.assertIn("Python, SQL", letter.json()["cover_letter"])

        updated = self.client.patch(
            f"/api/jobs/{job_id}",
            headers=self.headers(),
            json={"status": "interview", "cover_letter": letter.json()["cover_letter"]},
        )
        self.assertEqual(updated.json()["status"], "interview")
        tips = self.client.get(f"/api/jobs/{job_id}/prep")
        self.assertIn("questions", tips.json()["tips"][0].lower())
        self.assertIn("Python", tips.json()["tips"][1])
        self.assertIn("Python", tips.json()["matched_skills"])
        self.assertEqual(tips.json()["matched_skills"], ["Python", "SQL"])

        other_client = TestClient(easyply.app)
        with other_client:
            other_client.get("/api/session")
            other = other_client.post(
                "/api/auth/register",
                headers={"X-CSRF-Token": other_client.get("/api/session").json()["csrf_token"]},
                json={"name": "Other Student", "email": "other@example.edu", "password": "secure-password"},
            )
            self.assertEqual(other.status_code, 201, other.text)
            self.assertEqual(other_client.get(f"/api/jobs/{job_id}").status_code, 404)

        deleted = self.client.delete(f"/api/jobs/{job_id}", headers=self.headers())
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(self.client.get("/api/jobs").json(), [])

    def test_offer_link_rejects_private_addresses(self) -> None:
        self.register()
        response = self.client.post(
            "/api/parse-offer",
            headers=self.headers(),
            json={"url": "http://127.0.0.1/"},
        )
        self.assertEqual(response.status_code, 422)

    def test_html_extraction_keeps_the_offer_and_separates_headings(self) -> None:
        extracted = easyply.extract_offer(
            """
            <html><head><title>Listing</title>
            <meta name="description" content="Short summary"></head>
            <body><h1>Product Intern</h1><h2>About the role</h2>
            <p>Company: Example Inc</p><p>Location: Lyon</p>
            <p>Help with product research and customer interviews.</p></body></html>
            """,
            "https://example.com/jobs/product-intern",
            True,
        )
        self.assertEqual(extracted["title"], "Product Intern")
        self.assertEqual(extracted["company"], "Example Inc")
        self.assertEqual(extracted["location"], "Lyon")
        self.assertIn("customer interviews", extracted["description"])
        self.assertNotEqual(extracted["description"], "Short summary")

    def test_letter_has_useful_defaults_without_a_profile(self) -> None:
        letter = easyply.generate_letter(
            {"name": "Alex"},
            {"title": "Data Analyst Intern", "company": "Acme", "description": "Data analysis"},
        )
        self.assertIn("As a student,", letter)
        self.assertIn("contribute to data analysis", letter)

    def test_ai_generation_uses_gemini_only_after_consent(self) -> None:
        profile = {
            "name": "Alex",
            "email": "private@example.edu",
            "degree": "M2 Data Science",
            "skills": "Python",
        }
        job = {"title": "Data Intern", "company": "Acme", "description": "Python and data analysis"}
        with patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key", "GEMINI_MODEL": "test-model"}):
            with patch("langchain_google_genai.ChatGoogleGenerativeAI") as mock_model:
                mock_model.return_value.invoke.return_value = SimpleNamespace(
                    content="Dear Acme team, I am interested in the data internship."
                )
                response = easyply.generate_letter_with_ai(profile, job, consent_to_google=True)
                self.assertEqual(response["source"], "ai")
                self.assertIn("Dear Acme team", response["cover_letter"])
                self.assertIn("Review and personalise", response["notice"])
                invocation = mock_model.return_value.invoke.call_args.args[0]
                self.assertNotIn("private@example.edu", str(invocation))

            with patch("langchain_google_genai.ChatGoogleGenerativeAI") as mock_model:
                response = easyply.generate_letter_with_ai(profile, job, consent_to_google=False)
                self.assertEqual(response["source"], "local")
                self.assertNotIn("test-key", response["cover_letter"])
                mock_model.assert_not_called()

    def test_ai_generation_defaults_to_free_tier_model(self) -> None:
        with patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key"}, clear=True):
            with patch("langchain_google_genai.ChatGoogleGenerativeAI") as mock_model:
                mock_model.return_value.invoke.return_value = SimpleNamespace(
                    content="Dear Acme team, I am interested in the data internship."
                )
                easyply.generate_letter_with_ai(
                    {"name": "Alex"},
                    {"title": "Data Intern", "company": "Acme"},
                    consent_to_google=True,
                )
        self.assertEqual(mock_model.call_args.kwargs["model"], "gemini-3.6-flash")

    def test_ai_provider_failure_reports_local_fallback(self) -> None:
        with patch.dict(os.environ, {"GOOGLE_API_KEY": "test-key"}):
            with patch("langchain_google_genai.ChatGoogleGenerativeAI") as mock_model:
                mock_model.return_value.invoke.side_effect = TimeoutError("service timeout")
                response = easyply.generate_letter_with_ai(
                    {"name": "Alex"},
                    {"title": "Software Intern", "company": "Acme"},
                    consent_to_google=True,
                )
        self.assertEqual(response["source"], "local")
        self.assertIn("AI writing couldn't be reached", response["notice"])
        self.assertIn("Dear Hiring Team", response["cover_letter"])

    def test_missing_gemini_key_reports_local_fallback(self) -> None:
        with patch.dict(os.environ, {"GOOGLE_API_KEY": "", "GEMINI_API_KEY": ""}):
            response = easyply.generate_letter_with_ai(
                {"name": "Alex"},
                {"title": "Design Intern", "company": "Acme"},
                consent_to_google=True,
            )
        self.assertEqual(response["source"], "local")
        self.assertIn("AI writing isn't available", response["notice"])

    def test_account_delete_requires_password_and_removes_user_data(self) -> None:
        self.register()
        job = self.client.post(
            "/api/jobs",
            headers=self.headers(),
            json={"title": "Engineering Intern", "company": "Acme"},
        )
        self.assertEqual(job.status_code, 201, job.text)

        rejected = self.client.request(
            "DELETE",
            "/api/account",
            headers=self.headers(),
            json={"password": "wrong-password", "confirmation": "DELETE"},
        )
        self.assertEqual(rejected.status_code, 401)
        self.assertEqual(len(self.client.get("/api/jobs").json()), 1)

        deleted = self.client.request(
            "DELETE",
            "/api/account",
            headers=self.headers(),
            json={"password": "secure-password", "confirmation": "DELETE"},
        )
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(self.client.get("/api/jobs").status_code, 401)
        session = self.client.get("/api/session").json()
        self.csrf = session["csrf_token"]
        recreated = self.client.post(
            "/api/auth/register",
            headers=self.headers(),
            json={"name": "Alex Student", "email": "student@example.edu", "password": "secure-password"},
        )
        self.assertEqual(recreated.status_code, 201, recreated.text)
        self.assertEqual(self.client.get("/api/jobs").json(), [])

    def test_postgres_url_normalization_and_adapter_sql_translation(self) -> None:
        with patch.dict(os.environ, {"DATABASE_URL": "postgres://example-user:example-pass@db.example.com/db?sslmode=require"}):
            self.assertEqual(
                easyply.get_database_url(),
                "postgresql://example-user:example-pass@db.example.com/db?sslmode=require",
            )
            self.assertEqual(easyply.database_backend_name(), "postgres")
            health = self.client.get("/health")
            self.assertEqual(health.status_code, 200)
            self.assertEqual(health.json(), {"status": "ok", "database": "postgres"})

        executed: list[tuple[str, tuple]] = []

        class DummyCursor:
            def fetchone(self):
                return {"id": 42}

        class DummyConnection:
            def execute(self, sql: str, params: tuple):
                executed.append((sql, params))
                return DummyCursor()

        adapter = easyply.DatabaseAdapter(DummyConnection(), is_postgres=True)
        row = adapter.fetchone("SELECT id FROM users WHERE id = ?", (42,))
        self.assertEqual(row, {"id": 42})
        self.assertEqual(executed[0][0], "SELECT id FROM users WHERE id = %s")
        self.assertEqual(executed[0][1], (42,))

    def test_vercel_requires_database_url_instead_of_ephemeral_sqlite(self) -> None:
        with patch.object(easyply, "IS_VERCEL", True):
            with self.assertRaises(RuntimeError) as raised:
                easyply._connect_raw()
        self.assertIn("DATABASE_URL", str(raised.exception))

if __name__ == "__main__":
    unittest.main()
