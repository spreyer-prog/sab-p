from datetime import date

from odoo.exceptions import AccessError, ValidationError
from odoo.fields import Command
from odoo.tests.common import TransactionCase, new_test_user


class TestSabProductionWorkflow(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.partner = cls.env["res.partner"].create({"name": "Kunde Fertigung"})
        cls.project = cls.env["project.project"].create({"name": "Projekt Fertigung", "partner_id": cls.partner.id})
        cls.order = cls.env["sale.order"].create({"partner_id": cls.partner.id, "sab_project_id": cls.project.id})
        cls.bom = cls.env["sab.project.bom"].create({"name": "STL Fertigungstest", "order_id": cls.order.id, "project_id": cls.project.id})

    def test_production_requires_released_bom(self):
        with self.assertRaises(ValidationError):
            self.env["sab.production.order"].create({"name": "FA gesperrt", "bom_id": self.bom.id})

    def test_delivery_dates_follow_project_unless_overridden_per_cabinet(self):
        manager = new_test_user(self.env, login="syn_delivery_planner",
                                groups="base.group_user,project.group_project_manager,sales_team.group_sale_manager")
        employee = new_test_user(self.env, login="syn_delivery_employee",
                                 groups="base.group_user,sab_project.group_sab_employee")
        original, revised = date(2031, 4, 10), date(2031, 4, 17)
        early, late = date(2031, 4, 8), date(2031, 4, 22)
        self.project.sab_delivery_date = original
        order = self.env["sale.order"].create({
            "partner_id": self.partner.id, "sab_project_id": self.project.id, "sab_calculation_source": "schematic",
        })
        material = self.env["sab.product"].create({
            "name": "SYN Material Terminplanung", "price_mode": "fixed", "fixed_purchase_price": 10,
        })
        item = self.env["sab.calculation.item"].create({
            "name": "SYN Position", "quotation_text": "SYN Position",
            "product_line_ids": [Command.create({"product_id": material.id, "quantity": 1, "unit": "pcs"})],
        })
        line = self.env["sab.offer.calculation.line"]
        for offset, name in ((0, "UV1"), (100, "UV2")):
            line.create({"order_id": order.id, "line_type": "cabinet", "description": name, "sequence": offset + 10})
            line.create({"order_id": order.id, "calculation_item_id": item.id, "quantity": 1, "sequence": offset + 20})
            line.create({"order_id": order.id, "line_type": "cabinet_end", "sequence": offset + 30})
        order.action_sab_release_offer()
        order.write({"state": "sale"})
        order.action_generate_sab_cabinet_boms()
        cabinets = order.sab_matrix_cabinet_ids
        self.assertFalse(self.project.with_user(manager).sab_schedule_has_jobs)
        cabinets.action_release()
        order.action_sab_plan_missing_production()
        first, second = cabinets.production_order_ids.sorted("id")

        def check_dates(project_date, first_date, second_date):
            self.assertEqual(self.project.sab_delivery_date, project_date)
            offer = order.with_user(manager)
            self.assertEqual(offer.sab_has_split_delivery, first_date != second_date)
            self.assertEqual(len(offer.sab_schedule_cabinet_ids), 2)
            project_view = self.project.with_user(manager)
            self.assertTrue(project_view.sab_schedule_has_jobs)
            self.assertEqual(project_view.sab_schedule_cabinet_ids, offer.sab_schedule_cabinet_ids)
            jobs = self.env["sab.production.order"].with_user(manager).search(
                project_view.action_sab_cabinet_dates()["domain"])
            self.assertEqual(set(jobs.ids), {first.id, second.id})
            for job, expected in ((first, first_date), (second, second_date)):
                header = job.bom_id.cabinet_line_id.with_user(manager)
                self.assertIn(header, offer.sab_schedule_cabinet_ids)
                self.assertEqual(header.sab_schedule_job_id, job)
                self.assertEqual(header.sab_schedule_date, expected)
                self.assertEqual(header.sab_schedule_progress, job.progress_percent)
                self.assertEqual(header.sab_schedule_step, job.sab_current_step_label)
                self.assertEqual(header.sab_schedule_stock, job.sab_material_availability_label)
                self.assertEqual(job.delivery_date, expected)
                self.assertTrue(job.step_ids)
                self.assertEqual(set(job.step_ids.mapped("delivery_date")), {expected})

        check_dates(original, original, original)
        self.assertFalse(first.sab_cabinet_delivery_date or second.sab_cabinet_delivery_date)
        self.assertTrue(first.with_user(manager).sab_can_edit_delivery_date)
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            first.with_user(manager).with_context(sab_shown_date=early.isoformat()).action_sab_fix_project_date()
        first.with_user(manager).with_context(sab_shown_date=original.isoformat()).action_sab_fix_project_date()
        self.assertEqual(first.sab_cabinet_delivery_date, original)
        self.project.sab_delivery_date = revised
        check_dates(revised, original, revised)
        self.project.sab_delivery_date = original
        with self.assertRaises(AccessError), self.env.cr.savepoint():
            first.with_user(employee).write({"delivery_date": early})
        first.with_user(manager).write({"delivery_date": early})
        self.assertEqual(first.sab_cabinet_delivery_date, early)
        check_dates(original, early, original)
        self.project.sab_delivery_date = revised
        check_dates(revised, early, revised)
        second.with_user(manager).write({"delivery_date": late})
        self.env.invalidate_all()
        check_dates(revised, early, late)
        first.with_user(manager).write({"delivery_date": False})
        self.assertFalse(first.sab_cabinet_delivery_date)
        check_dates(revised, revised, late)
        self.project.sab_delivery_date = False
        check_dates(False, False, late)

    def _set_work_areas(self, archived):
        from ..models.sab_production_order import DEFAULT_PRODUCTION_STEPS
        for seq, _name, xmlid in DEFAULT_PRODUCTION_STEPS:
            self.env.ref(xmlid).active = seq not in archived

    def test_compact_areas_keep_every_operation_and_qualification(self):
        self._set_work_areas({20, 30, 40, 50, 80})
        self.bom.state = "released"
        job = self.env["sab.production.order"].create({"name": "FA Kompakt", "bom_id": self.bom.id})
        steps = job.step_ids.sorted("sequence")
        self.assertEqual(steps.mapped("sequence"), list(range(10, 81, 10)))
        self.assertEqual([step.work_area_id.code for step in steps],
                         ["mechanical_fabrication"] * 4 + ["electrical"] * 2 + ["testing"] * 2)
        self.assertTrue(all(step.work_area_id.active for step in steps))
        self.assertFalse(self.env.ref("sab_project.sab_work_area_final_inspection").active)
        _user, employee = self._legacy_employee("mechanical")
        steps[1].write({"responsible_employee_id": employee.id})
        with self.assertRaises(ValidationError), self.env.cr.savepoint():
            steps[-1].write({"responsible_employee_id": employee.id})

    def test_incomplete_areas_require_configuration(self):
        self._set_work_areas({80})
        self.bom.state = "released"
        with self.assertRaisesRegex(ValidationError, "Endkontrolle"):
            self.env["sab.production.order"].create({"name": "FA gesperrt", "bom_id": self.bom.id})

    def test_default_steps_receive_work_areas(self):
        self._set_work_areas(set())
        self.bom.state = "released"
        production = self.env["sab.production.order"].create({"name": "FA Bereiche", "bom_id": self.bom.id})
        steps = production.step_ids.sorted("sequence")
        self.assertEqual(steps[0].work_area_id, self.env.ref("sab_project.sab_work_area_mechanical_fabrication"))
        self.assertEqual(steps[1].work_area_id, self.env.ref("sab_project.sab_work_area_mechanical_assembly"))
        self.assertEqual(steps[5].work_area_id, self.env.ref("sab_project.sab_work_area_electrical"))
        self.assertEqual(steps[6].work_area_id, self.env.ref("sab_project.sab_work_area_testing"))

    def _legacy_employee(self, suffix):
        login = f"legacy.production.{suffix}@test.local"
        user = self.env["res.users"].with_context(no_reset_password=True).create({"name": f"Alt Mitarbeiter {suffix}", "login": login})
        employee = self.env["sab.employee.profile"].create({
            "name": f"Alt Mitarbeiter {suffix}", "login": login, "user_id": user.id,
            "work_area_ids": [(6, 0, [self.env.ref("sab_project.sab_work_area_mechanical_fabrication").id])],
        })
        return user, employee

    def test_legacy_step_migration_preserves_user_and_adds_profile_and_area(self):
        self.bom.state = "released"
        production = self.env["sab.production.order"].create({"name": "FA Altbestand", "bom_id": self.bom.id})
        step = production.step_ids.sorted("sequence")[0]
        user, employee = self._legacy_employee("open")
        self.env.cr.execute(
            "UPDATE sab_production_step SET work_area_id = NULL, responsible_employee_id = NULL, responsible_user_id = %s WHERE id = %s",
            [user.id, step.id],
        )
        step.invalidate_recordset(["work_area_id", "responsible_employee_id", "responsible_user_id"])
        self.assertFalse(step.work_area_id)
        self.assertFalse(step.responsible_employee_id)
        self.assertEqual(step.responsible_user_id, user)
        step.action_migrate_legacy_assignment()
        self.assertEqual(step.work_area_id, self.env.ref("sab_project.sab_work_area_mechanical_fabrication"))
        self.assertEqual(step.responsible_employee_id, employee)
        self.assertEqual(step.responsible_user_id, user)

    def test_legacy_step_migration_also_works_on_closed_production(self):
        self.bom.state = "released"
        production = self.env["sab.production.order"].create({"name": "FA Historisch", "bom_id": self.bom.id})
        step = production.step_ids.sorted("sequence")[0]
        user, employee = self._legacy_employee("closed")
        self.env.cr.execute(
            "UPDATE sab_production_step SET work_area_id = NULL, responsible_employee_id = NULL, responsible_user_id = %s WHERE id = %s",
            [user.id, step.id],
        )
        self.env.cr.execute("UPDATE sab_production_order SET state = 'done' WHERE id = %s", [production.id])
        production.invalidate_recordset(["state"])
        step.invalidate_recordset(["work_area_id", "responsible_employee_id", "responsible_user_id"])
        self.assertEqual(production.state, "done")
        with self.assertRaises(ValidationError):
            step.write({"note": "normal gesperrt"})
        step.action_migrate_legacy_assignment()
        self.assertEqual(step.work_area_id, self.env.ref("sab_project.sab_work_area_mechanical_fabrication"))
        self.assertEqual(step.responsible_employee_id, employee)
        self.assertEqual(step.responsible_user_id, user)

    def test_wrong_work_area_employee_assignment_is_rejected(self):
        self.bom.state = "released"
        production = self.env["sab.production.order"].create({"name": "FA Qualifikation", "bom_id": self.bom.id})
        step = production.step_ids.sorted("sequence")[1]
        user = self.env["res.users"].with_context(no_reset_password=True).create({"name": "Nur Elektrik", "login": "only.electrical@test.local"})
        employee = self.env["sab.employee.profile"].create({
            "name": "Nur Elektrik", "login": "only.electrical@test.local", "user_id": user.id,
            "work_area_ids": [(6, 0, [self.env.ref("sab_project.sab_work_area_electrical").id])],
        })
        with self.assertRaises(ValidationError):
            step.write({"responsible_employee_id": employee.id})

    def test_employee_can_only_claim_matching_work_area(self):
        self.bom.state = "released"
        production = self.env["sab.production.order"].create({"name": "FA Mitarbeiterbereich", "bom_id": self.bom.id})
        mechanical_step = production.step_ids.sorted("sequence")[0]
        electrical_step = production.step_ids.sorted("sequence")[5]
        mechanical_area = self.env.ref("sab_project.sab_work_area_mechanical_fabrication")
        employee = self.env["sab.employee.profile"].create({
            "name": "Mechanik Mitarbeiter", "login": "mechanic.workarea@test.local",
            "email": "mechanic.workarea@example.invalid", "work_area_ids": [(6, 0, [mechanical_area.id])],
            "mobile_access": True,
        })
        employee.action_create_or_update_user()
        mechanical_step.with_user(employee.user_id).action_claim()
        mechanical_step.invalidate_recordset(["responsible_employee_id", "responsible_user_id"])
        self.assertEqual(mechanical_step.responsible_employee_id, employee)
        self.assertEqual(mechanical_step.responsible_user_id, employee.user_id)
        # The record rule is deliberately the first security barrier: an employee
        # cannot even read/operate a free step outside their qualified work areas.
        with self.assertRaises(AccessError):
            electrical_step.with_user(employee.user_id).action_claim()

    def test_employee_can_claim_unassigned_step(self):
        self.bom.state = "released"
        production = self.env["sab.production.order"].create({"name": "FA Mitarbeiter", "bom_id": self.bom.id})
        step = production.step_ids.sorted("sequence")[:1]
        self.assertFalse(step.responsible_user_id)
        step.action_claim()
        self.assertEqual(step.responsible_user_id, self.env.user)
        self.assertEqual(step.project_id, self.project)
        self.assertEqual(step.production_state, "planned")

    def test_step_pause_and_resume(self):
        self.bom.state = "released"
        production = self.env["sab.production.order"].create({"name": "FA Pause", "bom_id": self.bom.id})
        step = production.step_ids.sorted("sequence")[:1]
        step.action_start()
        started_at = step.started_at
        self.assertEqual(step.state, "in_progress")
        step.action_pause()
        self.assertEqual(step.state, "paused")
        self.assertTrue(step.paused_at)
        step.action_start()
        self.assertEqual(step.state, "in_progress")
        self.assertFalse(step.paused_at)
        self.assertEqual(step.started_at, started_at)

    def test_production_start_and_finish_timestamps(self):
        self.bom.state = "released"
        production = self.env["sab.production.order"].create({"name": "FA Test", "bom_id": self.bom.id})
        self.assertEqual(production.state, "planned")
        self.assertFalse(production.started_at)
        self.assertEqual(len(production.step_ids), 8)
        first_step = production.step_ids.sorted("sequence")[:1]
        first_step.action_start()
        self.assertEqual(production.state, "in_progress")
        self.assertTrue(production.started_at)
        self.assertEqual(first_step.state, "in_progress")
        self.assertTrue(first_step.started_at)
        first_step.action_done()
        self.assertEqual(first_step.state, "done")
        self.assertTrue(first_step.finished_at)
        self.assertGreater(production.progress_percent, 0.0)
        self.assertLess(production.progress_percent, 100.0)
        for step in production.step_ids.filtered(lambda step: step.state != "done"):
            step.action_skip()
        production.action_mark_done()
        self.assertEqual(production.state, "done")
        self.assertTrue(production.finished_at)
        self.assertAlmostEqual(production.progress_percent, 100.0)
        with self.assertRaises(ValidationError):
            production.step_ids[:1].write({"note": "nachträglich"})
