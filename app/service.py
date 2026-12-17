"""Validation and SCD behavior independent of HTTP and SQL transport."""

import re
from datetime import datetime

DATE_FORMAT = "%Y-%m-%d"
MAX_UINT64 = (1 << 64) - 1


class BadRequest(Exception):
    pass


class NotFound(Exception):
    pass


def parse_date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return datetime.strptime(value, DATE_FORMAT).date()
    except ValueError:
        return None


def require_realty(repository, realty_id):
    if not repository.realty_exists(realty_id):
        raise NotFound()


def pagination(params):
    values = []
    for name, default in (("limit", "10"), ("offset", "0")):
        raw = params.get(name, [default])[0]
        significant = raw.lstrip("0") or "0"
        if (not re.fullmatch(r"[0-9]+", raw)
                or len(significant) > 20 or int(significant) > MAX_UINT64):
            raise BadRequest(f'invalid "{name}" parameter')
        values.append(int(significant))
    return values


class EnergosbytService:
    def __init__(self, repository):
        self.repository = repository

    def get_user(self, user_id):
        row = self.repository.get_user(user_id)
        if row is None:
            raise NotFound()
        return {"id": int(row["id"]), "fio": row["fio"],
                "phone": row["phone"], "phone_prev": row["phone_prev"]}

    def get_realty(self, realty_id):
        row = self.repository.get_realty(realty_id)
        if row is None:
            raise NotFound()
        return {"id": int(row["id"]), "address": row["address"],
                "square": int(row["square"]), "type": row["type"],
                "number": row["number"], "rooms": int(row["rooms"]),
                "floor": int(row["floor"]), "porch": int(row["porch"])}

    def get_readings(self, realty_id, params):
        date_from = parse_date(params.get("date_from", [None])[0])
        date_to = parse_date(params.get("date_to", [None])[0])
        if date_from is None:
            raise BadRequest('invalid "date_from" parameter')
        if date_to is None:
            raise BadRequest('invalid "date_to" parameter')
        if date_from > date_to:
            raise BadRequest('invalid "date_from" parameter')
        require_realty(self.repository, realty_id)
        rows = self.repository.list_readings(
            realty_id, date_from.isoformat(), date_to.isoformat()
        )
        readings = [{
            "reading_date": row["reading_date"], "user_id": int(row["user_id"]),
            "tariff_id": int(row["tariff_id"]), "gauge_id": int(row["gauge_id"]),
            "day_kw": int(row["day_kw"]), "night_kw": int(row["night_kw"]),
        } for row in rows]
        return {"readings": readings, "count": len(readings)}

    def get_invoices(self, realty_id, params):
        limit, offset = pagination(params)
        require_realty(self.repository, realty_id)
        count = self.repository.count_invoices(realty_id)
        rows = self.repository.list_invoices(realty_id, limit, offset)
        invoices = [{
            "tariff_id": int(row["tariff_id"]), "gauge_id": int(row["gauge_id"]),
            "day_kw": int(row["day_kw"]), "night_kw": int(row["night_kw"]),
            "price": int(row["price"]), "deadline": row["deadline"],
            "created_at": row["created_at"],
        } for row in rows]
        return {"invoices": invoices, "count": count}

    def get_tariff(self, params):
        day = parse_date(params.get("date", [None])[0])
        if day is None:
            raise BadRequest('invalid "date" parameter')
        row = self.repository.tariff_for_date(day.isoformat() + " 00:00:00")
        if row is None:
            raise NotFound()
        return {"id": int(row["id"]), "name": row["name"],
                "price_day_kwph": int(row["price_day_kwph"]),
                "price_night_kwph": int(row["price_night_kwph"]),
                "valid_from": row["valid_from"], "valid_to": row["valid_to"]}

    def get_payments(self, realty_id, params):
        limit, offset = pagination(params)
        require_realty(self.repository, realty_id)
        count = self.repository.count_payments(realty_id)
        rows = self.repository.list_payments(realty_id, limit, offset)
        payments = [{
            "price": int(row["price"]),
            "invoice_deadline": row["invoice_deadline"],
            "created_at": row["created_at"],
        } for row in rows]
        return {"payments": payments, "count": count}
