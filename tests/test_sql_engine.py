import unittest

from backend import main


class SqlEngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        main.db_manager.reset_to_sample()
        cls.schema = main.sql_engine.get_schema()

    def test_select_returns_rows_from_sample_database(self):
        sql = main.sql_engine.validate_sql(
            "SELECT COUNT(*) AS total FROM orders", self.schema
        )
        columns, rows = main.sql_engine.execute_sql(sql)

        self.assertEqual(columns, ["total"])
        self.assertGreater(rows[0]["total"], 0)

    def test_validator_rejects_non_select(self):
        with self.assertRaises(main.sql_engine.ValidationError):
            main.sql_engine.validate_sql("DELETE FROM orders", self.schema)

    def test_validator_rejects_unknown_column(self):
        with self.assertRaises(main.sql_engine.ValidationError):
            main.sql_engine.validate_sql("SELECT missing_column FROM orders", self.schema)
