from werkzeug.exceptions import BadRequest, NotFound

from odoo import http
from odoo.exceptions import AccessError, MissingError, ValidationError
from odoo.http import request


class SabMaterialMatrixExportController(http.Controller):
    @http.route('/sab/material-matrix/<string:scope>/<int:record_id>/xlsx',
                type='http', auth='user', methods=['GET'], readonly=True)
    def material_matrix_xlsx(self, scope, record_id, **kwargs):
        models = {'order': ('sale.order', 'Auftrag'),
                  'package': ('sab.project.bom', 'Gesamtstueckliste'),
                  'project': ('project.project', 'Projekt')}
        if scope not in models:
            raise NotFound()
        model, label = models[scope]
        try:
            record = request.env[model].browse(record_id).exists()
            if not record:
                raise NotFound()
            content = record._sab_matrix_export_content()
        except (AccessError, MissingError) as exc:
            raise NotFound() from exc
        except ValidationError as exc:
            raise BadRequest(str(exc)) from exc
        filename = 'SAB-P-Materialmatrix-%s-%s.xlsx' % (label, record_id)
        return request.make_response(content, headers=[
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', 'attachment; filename="%s"' % filename),
            ('Cache-Control', 'private, no-store'),
            ('X-Content-Type-Options', 'nosniff'),
        ])
