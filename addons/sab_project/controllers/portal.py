import base64

from odoo import http
from odoo.http import content_disposition, request
from odoo.tools.mimetypes import guess_mimetype
from werkzeug.exceptions import NotFound


class SabCustomerPortal(http.Controller):

    def _portal_partner(self):
        return request.env.user.partner_id.commercial_partner_id

    def _status_for_current_customer(self, status_id):
        partner = self._portal_partner()
        status = request.env["sab.customer.project.status"].sudo().browse(status_id).exists()
        if not status or not status.is_portal_visible_to(partner):
            raise NotFound()
        return status

    @http.route("/my/sab-projects", type="http", auth="user", methods=["GET"], website=True)
    def sab_projects(self, **kwargs):
        partner = self._portal_partner()
        statuses = request.env["sab.customer.project.status"].sudo().search([
            ("released", "=", True),
            ("portal_release_partner_id", "=", partner.id),
            ("partner_id.commercial_partner_id", "=", partner.id),
        ], order="project_id desc").filtered(lambda status: status.is_portal_visible_to(partner))
        return self._private_response(request.render("sab_project.portal_sab_projects", {
            "statuses": statuses,
            "page_name": "sab_projects",
        }))

    @http.route("/my/sab-projects/<int:status_id>", type="http", auth="user", methods=["GET"], website=True)
    def sab_project_detail(self, status_id, **kwargs):
        status = self._status_for_current_customer(status_id)
        project = status.project_id
        documents = request.env["sab.project.document"].sudo().search([
            ("project_id", "=", project.id),
            ("state", "=", "released"),
            ("customer_visible", "=", True),
            ("portal_release_partner_id", "=", self._portal_partner().id),
        ], order="document_type, name, version desc").filtered(
            lambda document: document.is_portal_visible_to(self._portal_partner()))
        photos = request.env["sab.employee.feedback"].sudo().search([
            ("project_id", "=", project.id),
            ("feedback_type", "=", "photo"),
            ("state", "=", "processed"),
            ("customer_visible", "=", True),
            ("portal_release_partner_id", "=", self._portal_partner().id),
        ], order="create_date desc").filtered(
            lambda photo: photo.is_portal_visible_to(self._portal_partner()))
        return self._private_response(request.render("sab_project.portal_sab_project_detail", {
            "status": status,
            "project": project,
            "documents": documents,
            "photos": photos,
            "page_name": "sab_project_detail",
        }))

    def _private_response(self, response):
        response.headers["Cache-Control"] = "private, no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @http.route("/my/sab-document/<int:document_id>/download", type="http", auth="user", methods=["GET"])
    def sab_document_download(self, document_id, **kwargs):
        partner = self._portal_partner()
        document = request.env["sab.project.document"].sudo().browse(document_id).exists()
        if not document or not document.is_portal_visible_to(partner):
            raise NotFound()
        payload = base64.b64decode(document.with_context(bin_size=False).file_data or b"")
        if not payload:
            raise NotFound()
        return self._private_response(request.make_response(payload, headers=[
            ("Content-Type", "application/octet-stream"),
            ("Content-Disposition", content_disposition(document.file_name or "dokument")),
        ]))

    @http.route("/my/sab-photo/<int:feedback_id>", type="http", auth="user", methods=["GET"])
    def sab_photo(self, feedback_id, **kwargs):
        partner = self._portal_partner()
        feedback = request.env["sab.employee.feedback"].sudo().browse(feedback_id).exists()
        if not feedback or not feedback.is_portal_visible_to(partner):
            raise NotFound()
        payload = base64.b64decode(feedback.with_context(bin_size=False).photo or b"")
        mimetype = guess_mimetype(payload) if payload else None
        if mimetype not in {"image/jpeg", "image/png", "image/gif", "image/webp"}:
            raise NotFound()
        return self._private_response(request.make_response(payload, headers=[
            ("Content-Type", mimetype),
        ]))
