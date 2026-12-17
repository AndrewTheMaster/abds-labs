"""SQL queries for the Energosbyt tables."""

import os


class EnergosbytRepository:
    def __init__(self, client):
        self.client = client
        self.database = os.environ["CLICKHOUSE_DATABASE"]

    def _one(self, query):
        rows = self.client.rows(query)
        return rows[0] if rows else None

    def realty_exists(self, realty_id):
        return int(self.client.scalar(
            f"SELECT count() AS c FROM {self.database}.dim_realty_dist WHERE id = {realty_id}"
        )) > 0

    def get_realty(self, realty_id):
        return self._one(
            f"SELECT id, address, square, type, number, rooms, floor, porch "
            f"FROM {self.database}.dim_realty_dist WHERE id = {realty_id} LIMIT 1"
        )

    def get_user(self, user_id):
        return self._one(
            f"SELECT id, fio, phone, phone_prev, created_at, updated_at "
            f"FROM {self.database}.dim_users_dist WHERE id = {user_id} LIMIT 1 SETTINGS final = 1"
        )

    def tariff_for_date(self, timestamp):
        return self._one(
            f"SELECT id, name, price_day_kwph, price_night_kwph, valid_from, valid_to "
            f"FROM {self.database}.dim_tariffs_dist "
            f"WHERE valid_from <= toDateTime('{timestamp}') "
            f"AND valid_to > toDateTime('{timestamp}') ORDER BY id LIMIT 1 SETTINGS final = 1"
        )

    def list_readings(self, realty_id, date_from, date_to):
        return self.client.rows(
            f"SELECT user_id, tariff_id, gauge_id, reading_date, day_kw, night_kw "
            f"FROM {self.database}.fact_meter_readings_dist "
            f"WHERE realty_id = {realty_id} "
            f"AND reading_date >= toDate('{date_from}') "
            f"AND reading_date <= toDate('{date_to}') ORDER BY reading_date SETTINGS final = 1"
        )

    def count_invoices(self, realty_id):
        return int(self.client.scalar(
            f"SELECT count() AS c FROM {self.database}.fact_invoice_dist WHERE realty_id = {realty_id}"
        ))

    def list_invoices(self, realty_id, limit, offset):
        return self.client.rows(
            f"SELECT tariff_id, gauge_id, day_kw, night_kw, price, deadline, created_at "
            f"FROM {self.database}.fact_invoice_dist WHERE realty_id = {realty_id} "
            f"ORDER BY created_at DESC LIMIT {limit} OFFSET {offset}"
        )

    def count_payments(self, realty_id):
        return int(self.client.scalar(
            f"SELECT count() AS c FROM {self.database}.fact_payments_dist "
            f"WHERE realty_id = {realty_id}"
        ))

    def list_payments(self, realty_id, limit, offset):
        return self.client.rows(
            f"SELECT price, invoice_deadline, created_at "
            f"FROM {self.database}.fact_payments_dist WHERE realty_id = {realty_id} "
            f"ORDER BY created_at DESC LIMIT {limit} OFFSET {offset}"
        )
