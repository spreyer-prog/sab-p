import base64

from odoo.tests import HttpCase, tagged


@tagged("post_install", "-at_install")
class TestSabPortalHttp(HttpCase):

    def test_customer_home_project_and_document_http_visibility(self):
        self.env.ref("sab_project.group_sab_customer_release").write({
            "user_ids": [(4, self.env.user.id)],
        })
        users = []
        projects = []
        statuses = []
        docs = []
        for suffix in ("A", "B"):
            partner = self.env["res.partner"].create({"name": "SAB HTTP Kunde " + suffix})
            user = self.env["res.users"].with_context(no_reset_password=True).create({
                "name": partner.name, "login": "sab.portal.http." + suffix.lower() + "@test.local",
                "lang": "de_DE" if suffix == "A" else "en_US",
                "partner_id": partner.id, "group_ids": [(6, 0, [self.env.ref("base.group_portal").id])],
            })
            project = self.env["project.project"].create({
                "name": "SAB HTTP Projekt exklusiv " + suffix, "partner_id": partner.id,
            })
            status = self.env["sab.customer.project.status"].create({
                "project_id": project.id,
                "milestone": "order_received" if suffix == "A" else "delivered",
            })
            status.action_release()
            document = self.env["sab.project.document"].create({
                "name": "SAB Kundenplan " + suffix, "project_id": project.id,
                "document_type": "drawing", "file_name": "Prüfplan.pdf",
                "file_data": base64.b64encode(("synthetic-plan-" + suffix).encode()),
            })
            document.action_release()
            document.action_release_to_customer()
            users.append(user)
            projects.append(project)
            statuses.append(status)
            docs.append(document)
        self.authenticate(users[0].login, "synthetic")
        home = self.url_open("/my/home")
        self.assertEqual(home.status_code, 200)
        self.assertIn("/my/sab-projects", home.text)
        listing = self.url_open("/my/sab-projects")
        self.assertEqual(listing.status_code, 200)
        self.assertIn(projects[0].name, listing.text)
        self.assertIn('style="width: 0%"', listing.text)
        self.assertNotIn(projects[1].name, listing.text)
        self.assertIn("no-store", listing.headers["Cache-Control"])
        detail = self.url_open("/my/sab-projects/%s" % statuses[0].id)
        self.assertEqual(detail.status_code, 200)
        self.assertIn(docs[0].name, detail.text)
        self.assertIn('style="width: 0%"', detail.text)
        self.assertEqual(self.url_open("/my/sab-projects/%s" % statuses[1].id).status_code, 404)
        for url in ("/de/my/sab-projects", "/de/my/sab-projects/%s" % statuses[0].id):
            localized = self.url_open(url)
            self.assertEqual(localized.status_code, 200)
            self.assertIn(projects[0].name, localized.text)
            self.assertNotIn(projects[1].name, localized.text)
            self.assertIn("no-store", localized.headers["Cache-Control"])
        self.assertEqual(self.url_open("/de/my/sab-projects/%s" % statuses[1].id).status_code, 404)
        own_url = "/my/sab-document/%s/download" % docs[0].id
        foreign_url = "/my/sab-document/%s/download" % docs[1].id
        download = self.url_open(own_url)
        self.assertEqual(download.status_code, 200)
        self.assertEqual(download.content, b"synthetic-plan-A")
        self.assertIn("no-store", download.headers["Cache-Control"])
        self.assertIn("attachment", download.headers["Content-Disposition"])
        self.assertEqual(self.url_open(foreign_url).status_code, 404)
        statuses[0].write({"milestone": "wiring"})
        self.env.flush_all()
        detail_url = "/my/sab-projects/%s" % statuses[0].id
        self.assertEqual(self.url_open(detail_url).status_code, 404)
        statuses[0].action_release()
        self.env.flush_all()
        for url in ("/my/sab-projects", detail_url):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn('style="width: 57%"', response.text)
        self.authenticate(users[1].login, "synthetic")
        for url in ("/my/sab-projects", "/my/sab-projects/%s" % statuses[1].id):
            response = self.url_open(url)
            self.assertEqual(response.status_code, 200)
            self.assertIn('style="width: 100%"', response.text)
        self.assertEqual(self.url_open(own_url).status_code, 404)
        self.assertEqual(self.url_open(foreign_url).content, b"synthetic-plan-B")
        docs[1].action_withdraw_customer_release()
        self.env.flush_all()
        self.assertEqual(self.url_open(foreign_url).status_code, 404)

        # Moving the same project contact to another commercial customer must
        # not transfer the previously approved project or its documents.
        company_a, company_b = users[0].partner_id, users[1].partner_id
        company_a.is_company = True
        company_b.is_company = True
        contact = self.env["res.partner"].create({"name": "Synthetic contact", "parent_id": company_a.id})
        projects[0].partner_id = contact
        statuses[0].action_release()
        docs[0].action_release_to_customer()
        contact.parent_id = company_b
        self.env.flush_all()
        listing = self.url_open("/my/sab-projects")
        self.assertEqual(listing.status_code, 200)
        self.assertNotIn(projects[0].name, listing.text)
        self.assertEqual(self.url_open(detail_url).status_code, 404)
        self.assertEqual(self.url_open(own_url).status_code, 404)
        statuses[0].action_release()
        self.env.flush_all()
        detail = self.url_open(detail_url)
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn(docs[0].name, detail.text)
        self.assertEqual(self.url_open(own_url).status_code, 404)
        docs[0].action_release_to_customer()
        self.env.flush_all()
        self.assertEqual(self.url_open(own_url).content, b"synthetic-plan-A")
