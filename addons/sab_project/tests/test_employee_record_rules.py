from lxml import etree
from odoo.exceptions import AccessError, ValidationError
from odoo.tests.common import TransactionCase


class TestSabEmployeeRecordRules(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from ..models.sab_production_order import DEFAULT_PRODUCTION_STEPS
        # The classic routing is the subject of these checks, even on compact demo builds.
        for _seq, _name, xmlid in DEFAULT_PRODUCTION_STEPS:
            cls.env.ref(xmlid).active = True
        groups = [cls.env.ref('base.group_user').id, cls.env.ref('sab_project.group_sab_employee').id]
        users = cls.env["res.users"].with_context(no_reset_password=True)
        cls.employee_a, cls.employee_b = users.create([
            {'name': 'Mitarbeiter ' + suffix.upper(), 'login': 'employee.' + suffix + '@test.local',
             'group_ids': [(6, 0, groups)]} for suffix in ('a', 'b')
        ])

        cls.area_mechanical = cls.env.ref("sab_project.sab_work_area_mechanical_fabrication")
        cls.area_mechanical_assembly = cls.env.ref("sab_project.sab_work_area_mechanical_assembly")
        cls.area_device = cls.env.ref("sab_project.sab_work_area_device_assembly")
        cls.profile_a = cls.env["sab.employee.profile"].create({
            "name": "Mitarbeiter A",
            "login": "employee.a@test.local",
            "user_id": cls.employee_a.id,
            "work_area_ids": [(6, 0, [cls.area_mechanical.id, cls.area_device.id])],
        })
        cls.profile_b = cls.env["sab.employee.profile"].create({
            "name": "Mitarbeiter B",
            "login": "employee.b@test.local",
            "user_id": cls.employee_b.id,
            "work_area_ids": [(6, 0, [cls.area_mechanical_assembly.id])],
        })

        cls.partner = cls.env["res.partner"].create({"name": "Record-Rule-Kunde"})
        cls.project = cls.env["project.project"].create({"name": "Record-Rule-Projekt", "partner_id": cls.partner.id})
        cls.order = cls.env["sale.order"].create({"partner_id": cls.partner.id, "sab_project_id": cls.project.id})
        cls.bom = cls.env["sab.project.bom"].create({"name": "STL Record Rule", "order_id": cls.order.id, "project_id": cls.project.id})
        cls.bom.state = "released"
        cls.production = cls.env["sab.production.order"].create({"name": "FA Record Rule", "bom_id": cls.bom.id})
        steps = cls.production.step_ids.sorted("sequence")
        cls.step_a = steps[0]
        cls.step_b = steps[1]
        cls.step_free = steps[2]
        cls.step_free_wrong_area = steps[6]
        cls.step_a.responsible_employee_id = cls.profile_a
        cls.step_b.responsible_employee_id = cls.profile_b

        cls.time_a = cls.env["sab.time.entry"].create({"project_id": cls.project.id, "production_step_id": cls.step_a.id, "user_id": cls.employee_a.id, "name": "Zeit A", "hours": 1.0})
        cls.time_b = cls.env["sab.time.entry"].create({"project_id": cls.project.id, "production_step_id": cls.step_b.id, "user_id": cls.employee_b.id, "name": "Zeit B", "hours": 1.0})

        cls.feedback_a = cls.env["sab.employee.feedback"].create({"name": "Feedback A", "production_step_id": cls.step_a.id, "user_id": cls.employee_a.id, "feedback_type": "note", "description": "A"})
        cls.feedback_b = cls.env["sab.employee.feedback"].create({"name": "Feedback B", "production_step_id": cls.step_b.id, "user_id": cls.employee_b.id, "feedback_type": "note", "description": "B"})

    def test_employee_sees_only_own_or_qualified_free_steps(self):
        visible = self.env["sab.production.step"].with_user(self.employee_a).search([("production_order_id", "=", self.production.id)])
        self.assertIn(self.step_a, visible)
        self.assertIn(self.step_free, visible)
        self.assertNotIn(self.step_b, visible)
        self.assertNotIn(self.step_free_wrong_area, visible)

    def test_employee_sees_only_own_times(self):
        visible = self.env["sab.time.entry"].with_user(self.employee_a).search([("project_id", "=", self.project.id)])
        self.assertIn(self.time_a, visible)
        self.assertNotIn(self.time_b, visible)

    def test_employee_sees_only_own_feedback(self):
        visible = self.env["sab.employee.feedback"].with_user(self.employee_a).search([("project_id", "=", self.project.id)])
        self.assertIn(self.feedback_a, visible)
        self.assertNotIn(self.feedback_b, visible)

    def test_employee_does_not_receive_time_cost_fields(self):
        fields = self.env["sab.time.entry"].with_user(self.employee_a).fields_get()
        self.assertNotIn("hourly_cost", fields)
        self.assertNotIn("cost_total", fields)

    def test_mobile_actions_use_dedicated_employee_views(self):
        for action_name, expected in (
            ("my_steps", [("step_kanban", "kanban"), ("step_form", "form")]),
            ("open_steps", [("step_kanban", "kanban"), ("step_form", "form")]),
            ("my_time_entries", [("time_entry_list", "list"), ("time_entry_form", "form")]),
        ):
            action = self.env.ref("sab_project.action_sab_employee_" + action_name)
            self.assertEqual(
                [(view_id, mode) for view_id, mode in action.views],
                [(self.env.ref("sab_project.view_sab_employee_" + view).id, mode)
                 for view, mode in expected],
            )
        model = self.env["sab.time.entry"].with_user(self.employee_a)
        for suffix, mode in (("list", "list"), ("form", "form")):
            view = self.env.ref("sab_project.view_sab_employee_time_entry_" + suffix)
            arch = etree.fromstring(model.get_view(view_id=view.id, view_type=mode)["arch"].encode())
            self.assertFalse(arch.xpath("//field[@name='hourly_cost' or @name='cost_total']"))
            if mode == "form":
                self.assertEqual(arch.xpath("//field[@name='project_id']")[0].get("readonly"),
                                 "production_step_id or state == 'confirmed'")

    def test_mobile_time_booking_totals_include_other_employees(self):
        model = self.env["sab.time.entry"].with_user(self.employee_a)
        # A standalone service/travel entry from Meine Zeiten, not a production step.
        entry = model.create({
            "project_id": self.project.id, "name": "Fahrt zur Montage",
            "activity_type": "travel", "hours": 2.5,
        })
        self.assertEqual(entry.user_id, self.employee_a)
        self.assertFalse(entry.production_step_id)
        self.assertEqual(self.project.sab_required_hours, 0.0)
        entry.action_confirm()
        self.project.invalidate_recordset(["sab_required_hours"])
        self.assertAlmostEqual(self.project.sab_required_hours, 2.5)
        self.time_b.with_user(self.employee_b).action_confirm()
        self.project.invalidate_recordset(["sab_required_hours"])
        self.assertAlmostEqual(self.project.sab_required_hours, 3.5)
        self.assertNotIn(self.time_b, model.search([("project_id", "=", self.project.id)]))
        entry.action_confirm()
        with self.assertRaises(ValidationError):
            entry.write({"state": "draft"})
        self.assertEqual(entry.state, "confirmed")
        self.assertAlmostEqual(self.project.sab_required_hours, 3.5)

    def test_completed_work_remains_available_for_own_explicit_time_booking(self):
        step = self.step_a.with_user(self.employee_a)
        active_action = step.action_open_time_entry()
        self.assertEqual(active_action["context"]["default_activity_type"], "mechanical")
        step.action_start()
        step.action_done()
        (self.production.step_ids - self.step_a).action_skip()
        self.production.action_mark_done()
        finished_at = self.step_a.finished_at
        time_model = self.env["sab.time.entry"].with_user(self.employee_a)
        original = time_model.search([("production_step_id", "=", step.id)])
        action = step.action_open_time_entry()
        context = action["context"]
        self.assertEqual(context["default_project_id"], self.project.id)
        self.assertEqual(context["default_production_step_id"], step.id)
        self.assertEqual(context["default_user_id"], self.employee_a.id)
        self.assertEqual(context["default_activity_type"], "mechanical")
        self.assertTrue(context["default_work_date"])
        self.assertEqual(time_model.search([("production_step_id", "=", step.id)]), original)
        entry = time_model.with_context(**context).create({"hours": 1.25})
        self.assertEqual(entry.state, "draft")
        self.assertEqual(entry.production_step_id, step)
        self.assertEqual(entry.activity_type, "mechanical")
        entry.action_confirm()
        self.assertAlmostEqual(self.project.sab_required_hours, 1.25)
        history = step.action_open_my_completed_step_times()
        self.assertEqual(set(time_model.search(history["domain"]).ids), set((original | entry).ids))
        self.assertEqual(self.step_a.state, "done")
        self.assertEqual(self.step_a.finished_at, finished_at)
        self.assertEqual(self.production.state, "done")
        with self.assertRaises(AccessError):
            self.step_a.with_user(self.employee_b).action_open_time_entry()
        with self.assertRaises(AccessError):
            self.step_a.with_user(self.employee_b).action_open_my_completed_step_times()
